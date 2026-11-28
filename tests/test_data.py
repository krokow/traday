from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from peabot.calendar import PARIS, TradingCalendar
from peabot.config import AppConfig
from peabot.data.provider import DataError, DataProvider, normalize_ohlcv
from peabot.data.recorder import Recorder, find_gaps
from peabot.data.store import BarStore
from peabot.data.synthetic import SyntheticProvider

NOW = datetime(2026, 11, 25, 18, 0, tzinfo=PARIS)


def test_normalize_rejects_incoherent_rows() -> None:
    idx = pd.date_range("2026-11-25 14:30", periods=4, freq="1min", tz="UTC")
    df = pd.DataFrame(
        {
            "Open": [10, 10, 10, np.nan],
            "High": [11, 9, 11, 11],  # ligne 2 : high < open
            "Low": [9, 9, -1, 9],  # ligne 3 : prix négatif
            "Close": [10.5, 10, 10, 10],
            "Volume": [1, 1, 1, 1],
        },
        index=idx,
    )
    clean, rejected = normalize_ohlcv(df)
    assert len(clean) == 1 and rejected == 3
    assert list(clean.columns) == ["open", "high", "low", "close", "volume"]
    assert str(clean.index.tz) == "UTC"


def test_synthetic_is_deterministic_and_protocol() -> None:
    p1, p2 = SyntheticProvider(seed=1), SyntheticProvider(seed=1)
    assert isinstance(p1, DataProvider)
    a = p1.fetch_bars("PSP5.PA", datetime(2026, 11, 25, tzinfo=PARIS), NOW)
    b = p2.fetch_bars("PSP5.PA", datetime(2026, 11, 25, tzinfo=PARIS), NOW)
    pd.testing.assert_frame_equal(a, b)
    assert len(a) == 510
    _clean, rej = normalize_ohlcv(a)
    assert rej == 0


def test_store_roundtrip_and_idempotent_upsert(tmp_path: object) -> None:
    store = BarStore(":memory:")
    df = SyntheticProvider().fetch_bars("PSP5.PA", datetime(2026, 11, 25, tzinfo=PARIS), NOW)
    assert store.upsert("PSP5.PA", "1m", df, "test") == 510
    store.upsert("PSP5.PA", "1m", df, "test")
    assert store.count("PSP5.PA", "1m") == 510
    back = store.load("PSP5.PA", "1m")
    pd.testing.assert_frame_equal(back, df, check_freq=False)
    assert store.days("PSP5.PA") == [date(2026, 11, 25)]


def test_find_gaps() -> None:
    start = datetime(2026, 11, 25, 15, 15, tzinfo=PARIS)
    end = datetime(2026, 11, 25, 15, 25, tzinfo=PARIS)
    idx = pd.date_range(start, end, freq="1min", inclusive="left").tz_convert("UTC")
    df = pd.DataFrame({"close": range(10)}, index=idx).drop(idx[[2, 3, 4, 7]])
    rep = find_gaps(df, "X", start.date(), start, end)
    assert rep.expected == 10 and rep.missing == 4 and rep.longest_gap_minutes == 3
    assert [n for _, n in rep.gaps] == [3, 1]


def _recorder(cfg: AppConfig, provider: SyntheticProvider, store: BarStore) -> Recorder:
    cal = TradingCalendar(cfg.calendar, cfg.window)
    return Recorder(
        provider, store, cal, ["PSP5.PA", "PUST.PA"], sleep=lambda s: None, max_retries=3
    )


def test_recorder_full_session(cfg: AppConfig) -> None:
    store = BarStore(":memory:")
    rep = _recorder(cfg, SyntheticProvider(missing_prob=0.05), store).run(NOW)
    assert rep.ok
    days = store.days("PSP5.PA")
    # du mercredi 18 au mercredi 25 : 6 jours ouvrés (le jour de départ compte)
    assert days[-1] == date(2026, 11, 25) and len(days) == 6
    gaps = rep.results[0].gaps
    assert gaps and all(0.8 < g.coverage < 1.0 for g in gaps)


def test_recorder_retries_transient_failure(cfg: AppConfig) -> None:
    calls = {"n": 0}

    def fail(sym: str, s: datetime, e: datetime) -> bool:
        calls["n"] += 1
        return calls["n"] <= 2  # deux pannes puis succès

    store = BarStore(":memory:")
    rep = _recorder(cfg, SyntheticProvider(fail=fail), store).run(NOW)
    assert rep.ok
    assert rep.results[0].attempts == 3


def test_recorder_persistent_failure_does_not_crash(cfg: AppConfig) -> None:
    store = BarStore(":memory:")
    prov = SyntheticProvider(fail=lambda sym, s, e: sym == "PSP5.PA")
    rep = _recorder(cfg, prov, store).run(NOW)
    assert not rep.ok
    by = {r.symbol: r for r in rep.results}
    assert not by["PSP5.PA"].ok and by["PUST.PA"].ok
    assert store.count("PUST.PA") > 0
    assert any(r[3] == "error" for r in store.runs())


def test_synthetic_failure_raises_dataerror() -> None:
    with pytest.raises(DataError):
        SyntheticProvider(fail=lambda *a: True).fetch_bars("X", NOW, NOW)
