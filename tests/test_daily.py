from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.research.daily import (
    RULES,
    abs_momentum,
    buy_hold,
    monthly,
    run_daily,
    run_dual_momentum,
    sma_filter,
    total_return,
)
from peabot.research.daily_report import daily_signal


def walk(n: int = 2000, seed: int = 0, drift: float = 0.0003) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", periods=n)
    return pd.Series(50 * np.exp(np.cumsum(rng.normal(drift, 0.012, n))), index=idx)


def test_no_look_ahead_daily(cfg: AppConfig) -> None:
    cm = CostModel(cfg.fees, cfg.instruments)
    c = walk()
    cut = c.index[1200]
    pert = c.copy()
    pert.loc[pert.index > cut] *= np.exp(
        np.random.default_rng(1).normal(0, 0.05, (pert.index > cut).sum())
    )
    for rule in RULES.values():
        _, e1 = run_daily(c, rule, cm, "PSP5.PA")
        _, e2 = run_daily(pert, rule, cm, "PSP5.PA")
        assert (e1.loc[:cut] == e2.loc[:cut]).all()


def test_signal_executes_next_day(cfg: AppConfig) -> None:
    cm = CostModel(cfg.fees, cfg.instruments)
    c = walk(300)

    def rule(x: pd.Series) -> pd.Series:
        s = pd.Series(0.0, index=x.index)
        s.iloc[100:] = 1.0  # signal d'achat à la clôture du jour 100
        return s

    _, eq = run_daily(c, rule, cm, "PSP5.PA")
    assert (eq.iloc[:101] == 10_000.0).all()  # rien jusqu'au jour 100 inclus
    assert eq.iloc[101] < 10_000.0  # achat à la clôture du jour 101 : frais payés


def test_buy_hold_one_trade_cash_never_negative(cfg: AppConfig) -> None:
    cm = CostModel(cfg.fees, cfg.instruments)
    r, eq = run_daily(walk(), buy_hold, cm, "PSP5.PA")
    assert r.trades == 1 and r.fees > 0 and (eq > 0).all()
    r2, _ = run_daily(walk(), sma_filter(200, 0.02), cm, "PSP5.PA")
    assert r2.trades > 1 and r2.fees > r.fees


def test_monthly_rule_changes_only_at_month_end() -> None:
    c = walk(800)
    m = monthly(abs_momentum(252))(c)
    changes = m.index[m.diff().fillna(0) != 0]
    per = pd.Series(pd.DatetimeIndex(c.index).to_period("M"), index=c.index)
    month_end = c.index[(per != per.shift(-1)).to_numpy()]
    assert set(changes) <= set(month_end)


def test_sma_band_hysteresis() -> None:
    c = pd.Series(
        [100.0] * 200 + [101.0, 103.0, 101.5, 99.5, 97.0],
        index=pd.bdate_range("2020-01-01", periods=205),
    )
    s = sma_filter(200, 0.02)(c)
    assert s.iloc[200] == 0 and s.iloc[201] == 1 and s.iloc[202] == 1 and s.iloc[203] == 1
    assert s.iloc[204] == 0


def test_dual_momentum_and_total_return(cfg: AppConfig) -> None:
    cm = CostModel(cfg.fees, cfg.instruments)
    a, b = walk(1500, 1, 0.0006), walk(1500, 2, -0.0004)
    r, eq = run_dual_momentum(a, b, cm, ("PUST.PA", "PSP5.PA"))
    assert r.trades >= 1 and (eq > 0).all()
    tr = total_return(pd.Series(1.0, index=pd.bdate_range("2020-01-01", periods=253)), 0.0252)
    assert abs(tr.iloc[-1] - (1 + 0.0252 / 252) ** 252) < 1e-12


def test_daily_signal(tmp_path: Path) -> None:
    c = walk(600, drift=0.001)
    pd.DataFrame({"Close": c}).to_csv(tmp_path / "PUST.PA.csv")
    s = daily_signal(tmp_path, "PUST.PA")
    assert s.momentum_12m is not None and s.momentum_invested == (s.momentum_12m > 0)
    assert s.sma200 is not None
