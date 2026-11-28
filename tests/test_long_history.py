from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from peabot.backtest.engine import run_backtest
from peabot.calendar import PARIS, TradingCalendar
from peabot.config import AppConfig, load_config
from peabot.data.histdata import HistDataCache, check_timezone, parse_zip
from peabot.data.proxy import make_proxy, validate_proxy
from peabot.data.synthetic import SyntheticProvider
from peabot.models import Side
from peabot.research.open_effect import day_table, walk_forward_rules
from tests.conftest import ROOT


def _zip(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("DAT_ASCII_NSXUSD_M1_2019.csv", "\n".join(lines) + "\n")
        z.writestr("DAT_ASCII_NSXUSD_M1_2019.txt", "info")
    return buf.getvalue()


def test_histdata_parse_fixed_est_to_utc() -> None:
    df = parse_zip(
        _zip(["20190115 093000;100;101;99;100.5;0", "20190715 093000;200;201;199;200;0"])
    )
    # UTC−5 fixe : 09:30 « EST » = 14:30 UTC en hiver comme en été
    assert list(df.index) == [
        pd.Timestamp("2019-01-15 14:30", tz="UTC"),
        pd.Timestamp("2019-07-15 14:30", tz="UTC"),
    ]
    assert df["volume"].min() >= 1.0 and df.loc[df.index[0], "close"] == 100.5


def test_histdata_download_flow_and_cache(tmp_path: Path) -> None:
    calls: list[str] = []

    def http(url: str, data: dict[str, str] | None = None, referer: str | None = None) -> bytes:
        calls.append(url)
        if data is None:
            return b'<input type="hidden" name="tk" id="tk" value="abc123" />'
        assert data["tk"] == "abc123" and data["fxpair"] == "NSXUSD" and referer
        return _zip(["20190115 093000;100;101;99;100.5;0"])

    c = HistDataCache(tmp_path, http=http, sleep=lambda s: None)
    assert c.periods(2024, date(2026, 2, 10)) == ["2024", "2025", "202601", "202602"]
    assert c.get("NSXUSD", "2019") is not None and len(calls) == 2
    assert c.get("NSXUSD", "2019") is not None and len(calls) == 2  # cache
    assert len(c.load("NSXUSD", 2019, date(2020, 1, 1))) == 1


def test_check_timezone_detects_open_spike() -> None:
    idx = pd.date_range("2019-07-01 13:20", "2019-07-01 13:40", freq="1min", tz="UTC")
    close = pd.Series(100.0, index=idx)
    close[pd.Timestamp("2019-07-01 13:30", tz="UTC")] = 101.0  # 09:30 New York (été)
    tz = check_timezone(pd.DataFrame({"close": close}))
    assert tz.idxmax() == "09:30"


def test_make_proxy_divides_by_fx_and_keeps_window() -> None:
    idx = pd.date_range("2026-11-25 12:00", "2026-11-25 18:00", freq="1min", tz="UTC")
    ind = pd.DataFrame(
        {"open": 200.0, "high": 202.0, "low": 198.0, "close": 200.0, "volume": 1.0}, index=idx
    )
    fx = pd.DataFrame({"close": 1.25}, index=idx[::5])
    p = make_proxy(ind, fx)
    t = pd.DatetimeIndex(p.index).tz_convert(PARIS).time
    assert t.min() >= time(13, 0) and t.max() < time(17, 35)
    assert np.allclose(p["close"], 160.0) and np.allclose(p["high"], 161.6)


def test_validate_proxy_identical_series() -> None:
    df = SyntheticProvider(seed=1).fetch_bars(
        "PSP5.PA", datetime(2026, 11, 2, tzinfo=PARIS), datetime(2026, 11, 14, tzinfo=PARIS)
    )
    v = validate_proxy(df, df, "PSP5.PA")
    assert (
        v is not None and v.corr_1m > 0.999 and v.corr_open_move > 0.999 and v.tracking_bps < 1e-6
    )


@pytest.fixture
def od_cfg() -> AppConfig:
    return load_config(ROOT / "config" / "open_drift.yaml").with_updates(
        strategy={"symbols": ["PSP5.PA"]}
    )


def test_config_extends_replaces_strategy_params(od_cfg: AppConfig) -> None:
    assert od_cfg.strategy.name == "open_drift"
    assert "range_minutes" not in od_cfg.strategy.params
    assert od_cfg.window.trading_start_offset_minutes == -10
    assert od_cfg.fees.profile == "utilisateur"


def _bars(seed: int = 9) -> pd.DataFrame:
    return SyntheticProvider(seed=seed, vol_per_min=0.0008).fetch_bars(
        "PSP5.PA", datetime(2026, 9, 1, tzinfo=PARIS), datetime(2026, 11, 26, tzinfo=PARIS)
    )


def test_open_drift_buys_before_us_open_and_exits_after(od_cfg: AppConfig) -> None:
    res = run_backtest(od_cfg, {"PSP5.PA": _bars()})
    cal = TradingCalendar(od_cfg.calendar, od_cfg.window)
    assert res.metrics.n_trades > 30
    for t in res.trades:
        w = cal.window(t.entry_ts.astimezone(PARIS).date())
        assert w is not None
        assert t.entry_ts == w.us_open - timedelta(minutes=5)  # 15h25 (ou 14h25)
        assert t.exit_ts <= w.us_open + timedelta(minutes=31)


def test_open_drift_filter_and_no_look_ahead(od_cfg: AppConfig) -> None:
    df = _bars()
    filt = od_cfg.with_updates(strategy={"params": {"gap_max": -0.002}})
    base = run_backtest(od_cfg, {"PSP5.PA": df})
    f = run_backtest(filt, {"PSP5.PA": df})
    assert 0 < f.metrics.n_trades < base.metrics.n_trades
    # perturber l'avenir (après 15h20 d'un jour donné) ne change pas la décision de ce jour
    cut = pd.Timestamp(datetime(2026, 10, 14, 15, 20, tzinfo=PARIS))
    pert = df.copy()
    fut = pert.index >= cut
    pert.loc[fut, ["open", "high", "low", "close"]] *= 1.05
    a = [e for e in f.journal.events if e.ts < cut]
    b = [e for e in run_backtest(filt, {"PSP5.PA": pert}).journal.events if e.ts < cut]
    assert [(e.ts, e.kind, repr(e.payload)) for e in a] == [
        (e.ts, e.kind, repr(e.payload)) for e in b
    ]


def test_open_drift_never_shorts(od_cfg: AppConfig) -> None:
    res = run_backtest(od_cfg, {"PSP5.PA": _bars(4)})
    pos = 0
    for fl in res.journal.fills:
        pos += fl.quantity if fl.side is Side.BUY else -fl.quantity
        assert pos >= 0


def test_day_table_and_walk_forward_rules(od_cfg: AppConfig) -> None:
    cal = TradingCalendar(od_cfg.calendar, od_cfg.window)
    df = SyntheticProvider(seed=2).fetch_bars(
        "PSP5.PA", datetime(2024, 1, 1, tzinfo=PARIS), datetime(2026, 11, 26, tzinfo=PARIS)
    )
    t = day_table(df, cal)
    assert len(t) > 600 and {"r5", "r30", "gap", "premarket", "weekday"} <= set(t.columns)
    # données synthétiques sans effet : le gain moyen avant coûts doit être ~0, coûts soustraits
    rows, oos = walk_forward_rules(t, 0.0, train_days=300, test_days=100)
    _, oos2 = walk_forward_rules(t, 50.0, train_days=300, test_days=100)
    assert rows and len(oos) > 0
    se = oos.std() / np.sqrt(len(oos))
    assert abs(oos.mean()) < 3 * se  # pas d'avantage détecté sur du bruit pur
    assert oos2.mean() < -40
    for r in rows:
        assert r.train_start < r.test_start
