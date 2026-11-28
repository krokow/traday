"""Backtest événementiel barre par barre, sans look-ahead, avec coûts réels.

Utilise exactement le même ``TradingSession`` / ``RiskEngine`` / ``PaperBroker`` que le mode paper.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

import pandas as pd

from peabot.calendar import PARIS, TradingCalendar
from peabot.config import AppConfig
from peabot.core.session import DayResult, TradingSession
from peabot.data.provider import df_to_bars, interval_to_timedelta
from peabot.execution.costs import CostModel
from peabot.execution.paper import PaperBroker
from peabot.journal import Journal
from peabot.models import Bar, Trade, money
from peabot.risk.engine import RiskEngine
from peabot.strategy.base import Strategy
from peabot.strategy.registry import build_strategy

from .metrics import Metrics, compute_metrics


@dataclass
class BacktestResult:
    metrics: Metrics
    trades: list[Trade]
    days: list[DayResult]
    equity_curve: list[tuple[datetime, Decimal]]
    journal: Journal
    skipped_days: dict[str, str] = field(default_factory=dict)


def available_days(bars: dict[str, pd.DataFrame]) -> list[date]:
    out: set[date] = set()
    for df in bars.values():
        if not df.empty:
            out |= set(pd.DatetimeIndex(df.index).tz_convert(PARIS).date)
    return sorted(out)


def run_backtest(
    cfg: AppConfig,
    bars: dict[str, pd.DataFrame],
    strategy: Strategy | None = None,
    costs: CostModel | None = None,
    days: list[date] | None = None,
    interval: str | None = None,
    keep_events: bool = True,
    on_day: Callable[[DayResult], None] | None = None,
    vix: pd.Series | None = None,
) -> BacktestResult:
    interval = interval or cfg.backtest.interval
    step = interval_to_timedelta(interval)
    cal = TradingCalendar(cfg.calendar, cfg.window)
    costs = costs or CostModel(cfg.fees, cfg.instruments)
    strategy = strategy or build_strategy(cfg.strategy, vix=vix)
    initial = money(Decimal(str(cfg.risk.initial_capital)))
    broker = PaperBroker(cfg.whitelist, costs, initial)
    risk = RiskEngine(cfg.risk, cfg.whitelist, costs, 0.0, use_kill_file=False)
    journal = Journal(None, keep_events=keep_events)
    session = TradingSession(cfg, strategy, broker, risk, costs, journal, step)

    symbols = [s for s in cfg.strategy.symbols if s in bars]
    all_bars: list[Bar] = []
    for s in symbols:
        all_bars.extend(df_to_bars(s, bars[s]))
    all_bars.sort(key=lambda b: (b.ts, b.symbol))
    by_day: dict[date, list[Bar]] = {}
    for b in all_bars:
        by_day.setdefault(b.ts.astimezone(PARIS).date(), []).append(b)

    wanted = days if days is not None else sorted(by_day)
    results: list[DayResult] = []
    curve: list[tuple[datetime, Decimal]] = []
    skipped: dict[str, str] = {}
    for d in wanted:
        st = cal.status(d)
        if not st.tradable or st.window is None:
            skipped[d.isoformat()] = st.reason
            continue
        w = st.window
        day_bars = [b for b in by_day.get(d, []) if w.activity_start <= b.ts < w.exchange_close]
        if not day_bars:
            skipped[d.isoformat()] = "aucune donnée"
            continue
        session.start_day(w)
        forced = False
        for b in day_bars:
            if not forced and b.ts > w.force_exit:
                session.on_clock(w.force_exit)
                forced = True
            session.on_bar_open(b)
            session.on_bar_close(b)
        session.on_clock(max(w.force_exit, day_bars[-1].ts + step))
        res = session.end_day(w.exchange_close)
        results.append(res)
        curve.append((w.exchange_close, res.end_equity))
        if on_day:
            on_day(res)

    trades = [t for r in results for t in r.trades]
    m = compute_metrics(initial, curve, trades, len(results))
    return BacktestResult(m, trades, results, curve, journal, skipped)
