"""Benchmarks naïfs, avec les mêmes coûts que la stratégie.

* ``cash`` : ne rien faire (P&L = 0).
* ``buy_and_hold`` : achat à l'ouverture US du premier jour, vente à la sortie forcée du dernier
  (référence de marché ; en pratique une détention de nuit, que le bot s'interdit par défaut).
* ``intraday_naive`` : chaque jour, achat à l'ouverture US et vente à l'heure limite, même taille
  max que la stratégie (``max_position_pct``) : « être exposé pendant la fenêtre, sans signal ».
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pandas as pd

from peabot.calendar import TradingCalendar
from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.models import Side, money, to_dec


@dataclass(frozen=True)
class BenchResult:
    name: str
    net_pnl: float
    net_return_pct: float
    n_trades: int
    total_costs: float


def _first_at_or_after(df: pd.DataFrame, t: pd.Timestamp) -> float | None:
    sub = df.loc[df.index >= t]
    return float(sub["open"].iloc[0]) if len(sub) else None


def _last_before(df: pd.DataFrame, t: pd.Timestamp) -> float | None:
    sub = df.loc[df.index < t]
    return float(sub["close"].iloc[-1]) if len(sub) else None


def _round_trip(
    costs: CostModel, symbol: str, cash: Decimal, buy_ref: float, sell_ref: float, frac: float
) -> tuple[Decimal, Decimal]:
    ref_b = to_dec(buy_ref)
    budget = cash * Decimal(str(frac))
    q = int(budget / (ref_b * Decimal("1.01")))
    while q > 0 and costs.estimate_buy_total(symbol, ref_b, q) > budget:
        q -= 1
    if q <= 0:
        return Decimal("0"), Decimal("0")
    b = costs.execution_price(Side.BUY, ref_b, q)
    s = costs.execution_price(Side.SELL, to_dec(sell_ref), q)
    fb = costs.commission(symbol, Side.BUY, b.price * q)
    fs = costs.commission(symbol, Side.SELL, s.price * q)
    pnl = money((s.price - b.price) * q - fb - fs)
    cost = money(fb + fs + b.spread_cost + s.spread_cost + b.slippage_cost + s.slippage_cost)
    return pnl, cost


def benchmarks(
    cfg: AppConfig,
    bars: dict[str, pd.DataFrame],
    days: list[date],
    costs: CostModel | None = None,
) -> list[BenchResult]:
    costs = costs or CostModel(cfg.fees, cfg.instruments)
    cal = TradingCalendar(cfg.calendar, cfg.window)
    init = Decimal(str(cfg.risk.initial_capital))
    sym = cfg.strategy.symbols[0]
    df = bars.get(sym)
    out = [BenchResult("cash (ne rien faire)", 0.0, 0.0, 0, 0.0)]
    windows = [w for w in (cal.window(d) for d in days) if w is not None]
    if df is None or df.empty or not windows:
        return out
    # buy & hold sur toute la période
    b = _first_at_or_after(df, pd.Timestamp(windows[0].trading_start))
    s = _last_before(df, pd.Timestamp(windows[-1].force_exit))
    if b is not None and s is not None:
        pnl, cost = _round_trip(costs, sym, init, b, s, 1.0)
        out.append(
            BenchResult("buy & hold (période)", float(pnl), float(pnl / init * 100), 1, float(cost))
        )
    # intraday naïf
    cash, tot_cost, n = init, Decimal("0"), 0
    for w in windows:
        day = df.loc[
            (df.index >= pd.Timestamp(w.trading_start)) & (df.index < pd.Timestamp(w.force_exit))
        ]
        if day.empty:
            continue
        pnl, cost = _round_trip(
            costs,
            sym,
            cash,
            float(day["open"].iloc[0]),
            float(day["close"].iloc[-1]),
            cfg.risk.max_position_pct,
        )
        cash += pnl
        tot_cost += cost
        n += 1
    out.append(
        BenchResult(
            "intraday naïf (achat ouverture US, vente heure limite)",
            float(cash - init),
            float((cash / init - 1) * 100),
            n,
            float(tot_cost),
        )
    )
    return out
