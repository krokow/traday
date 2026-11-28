"""Métriques de performance, toutes NETTES de frais, spread et slippage."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from peabot.models import Trade


@dataclass(frozen=True)
class Metrics:
    initial_capital: float
    final_equity: float
    net_pnl: float
    net_return_pct: float
    max_drawdown_pct: float
    profit_factor: float | None  # None si aucun trade ; inf si aucune perte
    expectancy: float | None  # P&L net moyen par trade (EUR)
    win_rate: float | None
    n_trades: int
    n_days: int
    total_fees: float
    total_spread: float
    total_slippage: float
    gross_pnl_before_costs: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def max_drawdown(equity: Sequence[float]) -> float:
    """Drawdown max en fraction (valeur positive)."""
    peak, mdd = -math.inf, 0.0
    for v in equity:
        peak = max(peak, v)
        if peak > 0:
            mdd = max(mdd, (peak - v) / peak)
    return mdd


def compute_metrics(
    initial_capital: Decimal,
    equity_curve: Sequence[tuple[datetime, Decimal]],
    trades: Sequence[Trade],
    n_days: int,
) -> Metrics:
    init = float(initial_capital)
    final = float(equity_curve[-1][1]) if equity_curve else init
    pnls = [float(t.pnl_net) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    fees = sum(float(t.fees) for t in trades)
    spread = sum(float(t.spread_cost) for t in trades)
    slip = sum(float(t.slippage_cost) for t in trades)
    if pnls:
        pf: float | None = (sum(wins) / -sum(losses)) if losses else math.inf
        exp: float | None = sum(pnls) / len(pnls)
        wr: float | None = len(wins) / len(pnls)
    else:
        pf = exp = wr = None
    curve = [init, *[float(e) for _, e in equity_curve]]
    return Metrics(
        initial_capital=init,
        final_equity=round(final, 2),
        net_pnl=round(final - init, 2),
        net_return_pct=round((final / init - 1) * 100, 4),
        max_drawdown_pct=round(max_drawdown(curve) * 100, 4),
        profit_factor=None if pf is None else (pf if math.isinf(pf) else round(pf, 4)),
        expectancy=None if exp is None else round(exp, 4),
        win_rate=None if wr is None else round(wr, 4),
        n_trades=len(pnls),
        n_days=n_days,
        total_fees=round(fees, 2),
        total_spread=round(spread, 2),
        total_slippage=round(slip, 2),
        gross_pnl_before_costs=round(final - init + fees + spread + slip, 2),
    )
