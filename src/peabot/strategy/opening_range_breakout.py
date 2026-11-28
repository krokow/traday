"""Opening Range Breakout (ORB) sur l'ouverture US. Aucune promesse de rentabilité.

* Plage haut/bas sur les ``range_minutes`` premières minutes après l'ouverture US.
* Entrée longue quand une barre CLÔTURE au-dessus du haut de plage (+ tampon).
* Filtres : largeur de plage min/max (volatilité), couverture de données, volume.
* Stop sous le bas de plage (ou % fixe), objectif en multiple du risque (R).
* Sortie temporelle forcée et contraintes de risque gérées par le cœur / RiskEngine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from peabot.calendar import SessionWindow
from peabot.strategy.base import Signal, SignalAction, StrategyContext


class ORBParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    range_minutes: int = Field(15, ge=1, le=120)
    breakout_buffer_bps: float = Field(2.0, ge=0)
    min_range_bps: float = Field(5.0, ge=0)
    max_range_bps: float = Field(150.0, gt=0)
    min_range_bar_coverage: float = Field(0.5, ge=0, le=1)
    volume_mult: float = Field(0.0, ge=0)
    stop_mode: Literal["range_low", "percent"] = "range_low"
    stop_pct: float = Field(0.004, gt=0, lt=0.5)
    stop_buffer_bps: float = Field(2.0, ge=0)
    target_r: float = Field(1.5, gt=0)
    max_entries_per_day: int = Field(1, ge=0)


@dataclass
class _SymState:
    high: float = float("-inf")
    low: float = float("inf")
    n_bars: int = 0
    volumes: list[float] = field(default_factory=list)
    complete: bool = False
    valid: bool = False


class OpeningRangeBreakout:
    name = "opening_range_breakout"

    def __init__(self, params: ORBParams | None = None) -> None:
        self.p = params or ORBParams()
        self.diagnostics: list[str] = []
        self._state: dict[str, _SymState] = {}
        self._range_start: datetime | None = None
        self._range_end: datetime | None = None

    def start_day(self, window: SessionWindow) -> None:
        self._state = {}
        self._range_start = window.trading_start
        self._range_end = window.trading_start + timedelta(minutes=self.p.range_minutes)

    def _complete(self, sym: str, st: _SymState, interval: timedelta) -> None:
        st.complete = True
        expected = max(1, int(timedelta(minutes=self.p.range_minutes) / interval))
        cov = st.n_bars / expected
        if st.n_bars == 0 or cov < self.p.min_range_bar_coverage:
            self.diagnostics.append(f"{sym}: plage invalide (couverture {cov:.0%})")
            return
        width_bps = (st.high - st.low) / st.low * 10_000
        if width_bps < self.p.min_range_bps:
            self.diagnostics.append(f"{sym}: plage trop étroite ({width_bps:.1f} bps)")
            return
        if width_bps > self.p.max_range_bps:
            self.diagnostics.append(f"{sym}: plage trop large ({width_bps:.1f} bps)")
            return
        st.valid = True
        self.diagnostics.append(
            f"{sym}: plage {st.low:.4f}–{st.high:.4f} ({width_bps:.1f} bps, {st.n_bars} barres)"
        )

    def on_bar(self, ctx: StrategyContext) -> list[Signal]:
        assert self._range_start is not None and self._range_end is not None
        bar, sym = ctx.bar, ctx.bar.symbol
        st = self._state.setdefault(sym, _SymState())
        if bar.ts < self._range_start:
            return []
        if bar.ts < self._range_end:
            st.high = max(st.high, bar.high)
            st.low = min(st.low, bar.low)
            st.n_bars += 1
            st.volumes.append(bar.volume)
            if bar.ts + ctx.interval >= self._range_end:
                self._complete(sym, st, ctx.interval)
            return []
        if not st.complete:
            self._complete(sym, st, ctx.interval)
        if not st.valid or ctx.position_qty > 0 or ctx.order_pending:
            return []
        if ctx.entries_today >= self.p.max_entries_per_day:
            return []
        trigger = st.high * (1 + self.p.breakout_buffer_bps / 10_000)
        if bar.close <= trigger:
            return []
        if self.p.volume_mult > 0 and st.volumes:
            avg = sum(st.volumes) / len(st.volumes)
            if bar.volume < self.p.volume_mult * avg:
                self.diagnostics.append(f"{sym}: cassure sans volume ignorée")
                return []
        if self.p.stop_mode == "range_low":
            stop = st.low * (1 - self.p.stop_buffer_bps / 10_000)
        else:
            stop = bar.close * (1 - self.p.stop_pct)
        return [
            Signal(
                SignalAction.ENTER_LONG,
                sym,
                bar.ts + ctx.interval,
                round(bar.close, 4),
                round(stop, 4),
                self.p.target_r,
                f"cassure du haut de plage {st.high:.4f} (clôture {bar.close:.4f})",
            )
        ]
