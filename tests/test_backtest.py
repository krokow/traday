from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd

from peabot.backtest.engine import run_backtest
from peabot.backtest.metrics import compute_metrics, max_drawdown
from peabot.calendar import PARIS
from peabot.config import AppConfig
from peabot.data.synthetic import SyntheticProvider
from peabot.execution.costs import CostModel
from peabot.models import Side, Trade, to_dec

DAY = date(2026, 11, 25)


def flat_day(day: date = DAY, price: float = 58.0) -> pd.DataFrame:
    idx = pd.date_range(
        datetime.combine(day, time(15, 0), tzinfo=PARIS),
        datetime.combine(day, time(17, 30), tzinfo=PARIS),
        freq="1min",
        inclusive="left",
    )
    df = pd.DataFrame(
        {"open": price, "high": price + 0.01, "low": price - 0.01, "close": price, "volume": 100.0},
        index=idx.tz_convert("UTC").rename("ts"),
    )
    return df


def setbar(df: pd.DataFrame, hhmm: str, o: float, h: float, lo: float, c: float) -> None:
    h_, m_ = map(int, hhmm.split(":"))
    ts = pd.Timestamp(datetime.combine(DAY, time(h_, m_), tzinfo=PARIS)).tz_convert("UTC")
    df.loc[ts, ["open", "high", "low", "close"]] = [o, h, lo, c]


def breakout_day() -> pd.DataFrame:
    df = flat_day()
    setbar(df, "15:31", 58.0, 58.10, 57.90, 58.0)  # plage 57.90–58.10 (~34 bps)
    setbar(df, "15:50", 58.05, 58.30, 58.05, 58.30)  # clôture au-dessus du haut -> signal
    setbar(df, "15:51", 58.32, 58.35, 58.30, 58.33)  # exécution à l'ouverture de 15:51
    for t in ["15:52", "15:53"]:
        setbar(df, t, 58.33, 58.35, 58.30, 58.33)
    later = df.index > pd.Timestamp(datetime.combine(DAY, time(15, 53), tzinfo=PARIS))
    df.loc[later, ["open", "close"]] = 58.33
    df.loc[later, "high"] = 58.34
    df.loc[later, "low"] = 58.32
    return df


def test_entry_executes_at_next_bar_open_and_flat_before_deadline(cfg: AppConfig) -> None:
    res = run_backtest(cfg, {"PSP5.PA": breakout_day()})
    j = res.journal
    sig = [e for e in j.events if e.kind == "signal"]
    assert len(sig) == 1 and sig[0].ts == datetime(2026, 11, 25, 15, 51, tzinfo=PARIS)
    buys = [f for f in j.fills if f.side is Side.BUY]
    assert len(buys) == 1
    assert buys[0].ts == datetime(2026, 11, 25, 15, 51, tzinfo=PARIS)
    costs = CostModel(cfg.fees, cfg.instruments)
    exp = costs.execution_price(Side.BUY, to_dec(58.32), buys[0].quantity)
    assert buys[0].price == exp.price  # ouverture de t+1, pas clôture de t
    sells = [f for f in j.fills if f.side is Side.SELL]
    assert len(sells) == 1
    deadline = datetime(2026, 11, 25, 17, 25, tzinfo=PARIS)
    assert sells[0].ts <= deadline and "sortie forcée" in sells[0].reason
    assert res.trades[0].pnl_net < 0  # prix inchangé : les coûts rendent le trade perdant


def test_stop_and_target(cfg: AppConfig) -> None:
    df = breakout_day()
    setbar(df, "16:10", 58.33, 58.34, 57.50, 57.60)  # stop sous 57.90 touché
    res = run_backtest(cfg, {"PSP5.PA": df})
    sells = [f for f in res.journal.fills if f.side is Side.SELL]
    assert sells[0].reason == "stop" and sells[0].price < Decimal("57.90")
    df2 = breakout_day()
    setbar(df2, "16:00", 58.33, 59.50, 58.33, 59.40)  # objectif 1.5R atteint
    res2 = run_backtest(cfg, {"PSP5.PA": df2})
    s2 = [f for f in res2.journal.fills if f.side is Side.SELL]
    assert s2[0].reason == "objectif" and res2.trades[0].pnl_net > 0


def test_no_look_ahead_future_perturbation(cfg: AppConfig) -> None:
    """Modifier les barres APRÈS T ne doit rien changer aux décisions prises AVANT T."""
    prov = SyntheticProvider(seed=7, vol_per_min=0.0012)
    start = datetime(2026, 11, 2, tzinfo=PARIS)
    end = datetime(2026, 11, 26, tzinfo=PARIS)
    df = prov.fetch_bars("PSP5.PA", start, end)
    base = run_backtest(cfg, {"PSP5.PA": df})
    assert base.metrics.n_trades > 0
    rng = np.random.default_rng(0)
    for cut_day in [date(2026, 11, 5), date(2026, 11, 12), date(2026, 11, 19)]:
        for hh, mm in [(15, 40), (16, 5), (16, 45)]:
            cut = pd.Timestamp(datetime.combine(cut_day, time(hh, mm), tzinfo=PARIS))
            pert = df.copy()
            fut = pert.index >= cut
            noise = np.exp(rng.normal(0, 0.01, fut.sum()))
            for c in ["open", "high", "low", "close"]:
                pert.loc[fut, c] = pert.loc[fut, c] * noise
            pert.loc[fut, "high"] = pert.loc[fut, ["open", "high", "low", "close"]].max(axis=1)
            pert.loc[fut, "low"] = pert.loc[fut, ["open", "high", "low", "close"]].min(axis=1)
            other = run_backtest(cfg, {"PSP5.PA": pert})

            def before(r: object, cut: pd.Timestamp = cut) -> list[tuple[object, ...]]:
                j = r.journal  # type: ignore[attr-defined]
                return [(e.ts, e.kind, e.symbol, repr(e.payload)) for e in j.events if e.ts < cut]

            assert before(base) == before(other)
            fb = [(f.ts, f.side, f.quantity, f.price) for f in base.journal.fills if f.ts < cut]
            fo = [(f.ts, f.side, f.quantity, f.price) for f in other.journal.fills if f.ts < cut]
            assert fb == fo


def test_all_positions_closed_every_day(cfg: AppConfig) -> None:
    prov = SyntheticProvider(seed=3, vol_per_min=0.0015, missing_prob=0.1)
    df = prov.fetch_bars(
        "PSP5.PA", datetime(2026, 10, 1, tzinfo=PARIS), datetime(2026, 11, 26, tzinfo=PARIS)
    )
    res = run_backtest(cfg, {"PSP5.PA": df})
    by_day: dict[date, int] = {}
    for f in res.journal.fills:
        d = f.ts.astimezone(PARIS).date()
        by_day[d] = by_day.get(d, 0) + (f.quantity if f.side is Side.BUY else -f.quantity)
        if f.side is Side.SELL:
            assert f.ts.astimezone(PARIS).time() <= time(17, 25)
        else:
            assert time(14, 30) <= f.ts.astimezone(PARIS).time() < time(17, 20)
    assert all(v == 0 for v in by_day.values())
    for r in res.days:
        assert r.end_equity > 0


def test_costs_are_included(cfg: AppConfig) -> None:
    prov = SyntheticProvider(seed=11, vol_per_min=0.0012)
    df = prov.fetch_bars(
        "PSP5.PA", datetime(2026, 10, 1, tzinfo=PARIS), datetime(2026, 11, 26, tzinfo=PARIS)
    )
    free = CostModel(cfg.fees, cfg.instruments, fee_multiplier=0, spread_bps=0, slippage_bps=0)
    a = run_backtest(cfg, {"PSP5.PA": df})
    b = run_backtest(cfg, {"PSP5.PA": df}, costs=free)
    assert a.metrics.total_fees > 0 and b.metrics.total_fees == 0
    assert a.metrics.n_trades > 0
    assert (
        abs(
            a.metrics.gross_pnl_before_costs
            - a.metrics.net_pnl
            - (a.metrics.total_fees + a.metrics.total_spread + a.metrics.total_slippage)
        )
        < 1e-6
    )


def test_metrics_basic() -> None:
    assert math.isclose(max_drawdown([100, 120, 90, 130, 117]), 0.25)
    t0 = datetime(2026, 1, 1, tzinfo=PARIS)

    def tr(p: str) -> Trade:
        z = Decimal("0")
        return Trade("X", 1, t0, z, t0, z, Decimal("1"), z, z, Decimal(p), "x")

    trades = [tr("10"), tr("-5"), tr("20"), tr("-5")]
    curve = [
        (t0 + timedelta(days=i), Decimal(v)) for i, v in enumerate(["1010", "1005", "1025", "1020"])
    ]
    m = compute_metrics(Decimal("1000"), curve, trades, 4)
    assert m.profit_factor == 3.0 and m.win_rate == 0.5 and m.expectancy == 5.0
    assert m.net_return_pct == 2.0 and m.n_trades == 4 and m.total_fees == 4.0
    empty = compute_metrics(Decimal("1000"), [], [], 0)
    assert empty.profit_factor is None and empty.net_pnl == 0
