"""Walk-forward (fenêtres glissantes entraînement/test) et analyse de sensibilité aux coûts."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd

from peabot.backtest.engine import BacktestResult, available_days, run_backtest
from peabot.backtest.metrics import Metrics, compute_metrics
from peabot.calendar import TradingCalendar
from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.models import money


@dataclass
class WFWindow:
    train: list[date]
    test: list[date]
    best_params: dict[str, Any]
    train_score: float
    test_metrics: Metrics


@dataclass
class WalkForwardResult:
    windows: list[WFWindow]
    oos_metrics: Metrics | None
    n_days: int
    message: str = ""
    grid_size: int = 0
    oos_days: list[date] = field(default_factory=list)


def _grid(grid: dict[str, list[Any]]) -> list[dict[str, Any]]:
    if not grid:
        return [{}]
    keys = sorted(grid)
    return [
        dict(zip(keys, vals, strict=True)) for vals in itertools.product(*(grid[k] for k in keys))
    ]


def _with_params(cfg: AppConfig, params: dict[str, Any]) -> AppConfig:
    return cfg.with_updates(strategy={"params": {**cfg.strategy.params, **params}})


def tradable_data_days(cfg: AppConfig, bars: dict[str, pd.DataFrame]) -> list[date]:
    cal = TradingCalendar(cfg.calendar, cfg.window)
    return [d for d in available_days(bars) if cal.status(d).tradable]


def walk_forward(
    cfg: AppConfig,
    bars: dict[str, pd.DataFrame],
    train_days: int | None = None,
    test_days: int | None = None,
    grid: dict[str, list[Any]] | None = None,
    interval: str | None = None,
    vix: pd.Series | None = None,
) -> WalkForwardResult:
    tr = train_days or cfg.walkforward.train_days
    te = test_days or cfg.walkforward.test_days
    combos = _grid(grid if grid is not None else cfg.walkforward.grid)
    days = tradable_data_days(cfg, bars)
    if len(days) < tr + te:
        return WalkForwardResult(
            [],
            None,
            len(days),
            f"données insuffisantes : {len(days)} jours tradables, il en faut au moins {tr + te} "
            f"({tr} entraînement + {te} test). Continuez l'enregistrement quotidien.",
            len(combos),
        )
    windows: list[WFWindow] = []
    oos_trades = []
    oos_curve = []
    # chaque fenêtre de test repart du capital initial ; la courbe OOS cumule les P&L
    init = money(Decimal(str(cfg.risk.initial_capital)))
    equity = init
    i = 0
    while i + tr + te <= len(days):
        train, test = days[i : i + tr], days[i + tr : i + tr + te]
        best: tuple[float, int, dict[str, Any]] | None = None
        for k, params in enumerate(combos):
            r = run_backtest(
                _with_params(cfg, params), bars, days=train, interval=interval, keep_events=False
            )
            score = r.metrics.net_pnl
            if best is None or score > best[0]:
                best = (score, k, params)
        assert best is not None
        test_res: BacktestResult = run_backtest(
            _with_params(cfg, best[2]),
            bars,
            days=test,
            interval=interval,
            keep_events=False,
            vix=vix,
        )
        windows.append(WFWindow(train, test, best[2], best[0], test_res.metrics))
        oos_trades.extend(test_res.trades)
        for ts, eq in test_res.equity_curve:
            oos_curve.append((ts, equity + (eq - init)))
        if test_res.equity_curve:
            equity = equity + (test_res.equity_curve[-1][1] - init)
        i += te
    oos_days = [d for w in windows for d in w.test]
    m = compute_metrics(init, oos_curve, oos_trades, len(oos_days))
    return WalkForwardResult(windows, m, len(days), "", len(combos), oos_days)


@dataclass(frozen=True)
class SensitivityRow:
    fee_multiplier: float
    spread_bps: float
    slippage_bps: float
    net_pnl: float
    n_trades: int
    profit_factor: float | None
    total_costs: float


def sensitivity(
    cfg: AppConfig,
    bars: dict[str, pd.DataFrame],
    fee_multipliers: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0),
    spreads_bps: tuple[float, ...] = (0.0, 2.0, 5.0, 10.0, 20.0),
    days: list[date] | None = None,
    interval: str | None = None,
    vix: pd.Series | None = None,
) -> list[SensitivityRow]:
    rows: list[SensitivityRow] = []
    # le spread supposé doit rester sous le seuil de refus, sinon aucun trade n'est possible
    for fm in fee_multipliers:
        for sp in spreads_bps:
            costs = CostModel(cfg.fees, cfg.instruments, fee_multiplier=fm, spread_bps=sp)
            r = run_backtest(
                cfg, bars, costs=costs, days=days, interval=interval, keep_events=False
            )
            m = r.metrics
            rows.append(
                SensitivityRow(
                    fm,
                    sp,
                    cfg.fees.slippage_bps,
                    m.net_pnl,
                    m.n_trades,
                    m.profit_factor,
                    round(m.total_fees + m.total_spread + m.total_slippage, 2),
                )
            )
    return rows
