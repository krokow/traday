from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

from peabot.backtest.benchmarks import benchmarks
from peabot.backtest.engine import run_backtest
from peabot.backtest.metrics import Metrics
from peabot.backtest.report import backtest_report, sensitivity_report, verdict, walkforward_report
from peabot.backtest.walkforward import sensitivity, tradable_data_days, walk_forward
from peabot.calendar import PARIS
from peabot.config import AppConfig
from peabot.data.synthetic import SyntheticProvider


@pytest.fixture(scope="module")
def bars() -> dict[str, pd.DataFrame]:
    prov = SyntheticProvider(seed=5, vol_per_min=0.0012)
    df = prov.fetch_bars(
        "PSP5.PA", datetime(2026, 9, 1, tzinfo=PARIS), datetime(2026, 11, 26, tzinfo=PARIS)
    )
    return {"PSP5.PA": df}


def test_walk_forward_windows_do_not_overlap(cfg: AppConfig, bars: dict[str, pd.DataFrame]) -> None:
    wf = walk_forward(cfg, bars, train_days=10, test_days=5, grid={"range_minutes": [5, 15]})
    assert wf.oos_metrics is not None and len(wf.windows) >= 5
    for w in wf.windows:
        assert max(w.train) < min(w.test)  # test strictement après l'entraînement
    tests = [d for w in wf.windows for d in w.test]
    assert len(tests) == len(set(tests))  # pas de recouvrement des tests
    assert wf.oos_metrics.n_trades == sum(w.test_metrics.n_trades for w in wf.windows)
    txt = walkforward_report(wf, benchmarks(cfg, bars, wf.oos_days), "SYNTHÉTIQUE")
    assert "HORS ÉCHANTILLON" in txt and "Biais" in txt


def test_walk_forward_insufficient_data(cfg: AppConfig, bars: dict[str, pd.DataFrame]) -> None:
    wf = walk_forward(cfg, bars, train_days=200, test_days=5)
    assert wf.oos_metrics is None and "insuffisantes" in wf.message
    assert "insuffisantes" in walkforward_report(wf, [], "x")


def test_benchmarks(cfg: AppConfig, bars: dict[str, pd.DataFrame]) -> None:
    days = tradable_data_days(cfg, bars)
    b = benchmarks(cfg, bars, days)
    names = [x.name for x in b]
    assert names[0].startswith("cash") and b[0].net_pnl == 0
    assert any("buy & hold" in n for n in names) and any("intraday" in n for n in names)
    intraday = next(x for x in b if "intraday" in x.name)
    assert intraday.n_trades == len(days) and intraday.total_costs > 0


def test_sensitivity_costs_monotonic(cfg: AppConfig, bars: dict[str, pd.DataFrame]) -> None:
    rows = sensitivity(cfg, bars, fee_multipliers=(0.0, 1.0, 2.0), spreads_bps=(0.0, 10.0))
    assert len(rows) == 6
    by = {(r.fee_multiplier, r.spread_bps): r for r in rows}
    assert by[(0.0, 0.0)].net_pnl >= by[(1.0, 0.0)].net_pnl >= by[(2.0, 0.0)].net_pnl
    assert by[(1.0, 0.0)].net_pnl >= by[(1.0, 10.0)].net_pnl
    assert "Sensibilité" in sensitivity_report(rows, "x")


def _m(pnl: float, gross: float, n: int) -> Metrics:
    return Metrics(
        1000, 1000 + pnl, pnl, pnl / 10, 1.0, 1.0, pnl / max(n, 1), 0.5, n, 5, 1, 1, 1, gross
    )


def test_verdict_is_honest() -> None:
    v = " ".join(verdict(_m(-10, 5, 50)))
    assert "ne bat pas ses coûts" in v and "absorbent" in v
    v2 = " ".join(verdict(_m(10, 20, 5)))
    assert "trop petit" in v2 and "PAS une preuve" in v2
    assert "Aucun trade" in verdict(_m(0, 0, 0))[0]
    from peabot.backtest.benchmarks import BenchResult

    v3 = " ".join(verdict(_m(-10, 5, 50), [BenchResult("buy & hold", -50.0, -5.0, 1, 2.0)]))
    assert "fait mieux que" in v3 and "pas un mérite" in v3


def test_backtest_report_contains_costs_and_biases(
    cfg: AppConfig, bars: dict[str, pd.DataFrame]
) -> None:
    r = run_backtest(cfg, bars)
    days = tradable_data_days(cfg, bars)
    txt = backtest_report(
        "Backtest", r.metrics, benchmarks(cfg, bars, days), days, r.skipped_days, "SYNTH"
    )
    for s in ["Frais de courtage cumulés", "Verdict", "Surapprentissage", "Survivorship"]:
        assert s in txt
