"""Enregistreur quotidien de barres 1 min (lançable par cron), avec reprise et détection de trous.

Yahoo ne fournit que ~8 jours de 1 min : l'enregistreur relit les ``lookback_days`` derniers
jours à chaque passage (upsert idempotent), ce qui rattrape automatiquement un passage manqué.
"""

from __future__ import annotations

import logging
import time as _time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from peabot.calendar import PARIS, TradingCalendar
from peabot.data.provider import DataError, DataProvider, interval_to_timedelta
from peabot.data.store import BarStore

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GapReport:
    symbol: str
    day: date
    expected: int
    present: int
    missing: int
    longest_gap_minutes: int
    gaps: list[tuple[datetime, int]] = field(default_factory=list)

    @property
    def coverage(self) -> float:
        return self.present / self.expected if self.expected else 0.0


def find_gaps(
    df: pd.DataFrame,
    symbol: str,
    day: date,
    start: datetime,
    end: datetime,
    interval: str = "1m",
) -> GapReport:
    """Compare les barres présentes à la grille attendue sur [start, end)."""
    step = interval_to_timedelta(interval)
    grid = pd.date_range(start, end - step, freq=step).tz_convert("UTC")
    have = pd.DatetimeIndex(df.index[(df.index >= start) & (df.index < end)])
    missing_idx = grid.difference(have)
    gaps: list[tuple[datetime, int]] = []
    run_start: pd.Timestamp | None = None
    prev: pd.Timestamp | None = None
    n = 0
    for ts in missing_idx:
        if prev is not None and ts - prev == step:
            n += 1
        else:
            if run_start is not None:
                gaps.append((run_start.to_pydatetime(), n))
            run_start, n = ts, 1
        prev = ts
    if run_start is not None:
        gaps.append((run_start.to_pydatetime(), n))
    longest = max((g[1] for g in gaps), default=0)
    mins = int(step.total_seconds() // 60) or 1
    return GapReport(
        symbol, day, len(grid), len(grid) - len(missing_idx), len(missing_idx), longest * mins, gaps
    )


@dataclass
class SymbolResult:
    symbol: str
    ok: bool
    n_bars: int
    attempts: int
    message: str = ""
    gaps: list[GapReport] = field(default_factory=list)


@dataclass
class RecordReport:
    results: list[SymbolResult]

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.results)


class Recorder:
    def __init__(
        self,
        provider: DataProvider,
        store: BarStore,
        calendar: TradingCalendar,
        symbols: list[str],
        interval: str = "1m",
        lookback_days: int = 7,
        max_retries: int = 3,
        backoff_seconds: float = 5.0,
        sleep: Callable[[float], None] = _time.sleep,
    ) -> None:
        self.provider = provider
        self.store = store
        self.calendar = calendar
        self.symbols = symbols
        self.interval = interval
        self.lookback_days = lookback_days
        self.max_retries = max_retries
        self.backoff = backoff_seconds
        self.sleep = sleep

    def _fetch_with_retry(
        self, symbol: str, start: datetime, end: datetime
    ) -> tuple[pd.DataFrame, int]:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return self.provider.fetch_bars(symbol, start, end, self.interval), attempt
            except DataError as exc:
                last_exc = exc
                log.warning(
                    "échec récupération, nouvelle tentative",
                    extra={"symbol": symbol, "attempt": attempt, "error": str(exc)},
                )
                if attempt < self.max_retries:
                    self.sleep(self.backoff * 2 ** (attempt - 1))
        raise DataError(f"{symbol}: {self.max_retries} tentatives échouées ({last_exc})")

    def run(self, now: datetime) -> RecordReport:
        end = now
        start = (
            (now - timedelta(days=self.lookback_days))
            .astimezone(PARIS)
            .replace(hour=0, minute=0, second=0, microsecond=0)
        )
        results: list[SymbolResult] = []
        for sym in self.symbols:
            try:
                df, attempts = self._fetch_with_retry(sym, start, end)
            except DataError as exc:
                log.error("enregistrement impossible", extra={"symbol": sym, "error": str(exc)})
                self.store.log_run(sym, self.interval, "error", 0, self.max_retries, str(exc))
                results.append(SymbolResult(sym, False, 0, self.max_retries, str(exc)))
                continue
            n = self.store.upsert(sym, self.interval, df, self.provider.name)
            gaps = self.gap_reports(sym, start.date(), now)
            self.store.log_run(sym, self.interval, "ok", n, attempts, "")
            for g in gaps:
                level = logging.WARNING if g.coverage < 0.8 else logging.INFO
                log.log(
                    level,
                    "couverture fenêtre",
                    extra={
                        "symbol": sym,
                        "day": g.day.isoformat(),
                        "coverage": round(g.coverage, 3),
                        "missing": g.missing,
                        "longest_gap_min": g.longest_gap_minutes,
                    },
                )
            log.info("barres enregistrées", extra={"symbol": sym, "n": n, "attempts": attempts})
            results.append(SymbolResult(sym, True, n, attempts, "", gaps))
        return RecordReport(results)

    def gap_reports(self, symbol: str, first: date, now: datetime) -> list[GapReport]:
        """Trous dans la fenêtre de session [activity_start, force_exit) des jours tradables."""
        out: list[GapReport] = []
        for d in self.calendar.trading_days(first, now.astimezone(PARIS).date()):
            w = self.calendar.window(d)
            if w is None or w.force_exit > now:
                continue
            df = self.store.load(symbol, self.interval, w.activity_start, w.force_exit)
            out.append(find_gaps(df, symbol, d, w.activity_start, w.force_exit, self.interval))
        return out
