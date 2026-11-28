"""« Open drift » : acheter juste AVANT l'ouverture US, revendre peu après (stratégie de l'utilisateur).

Hypothèse testée : l'ouverture US (15h30 Paris, 14h30 certaines semaines) fait monter l'ETF.
Décision à ``us_open + entry_offset_minutes`` (négatif = avant l'ouverture), exécution à la barre
suivante ; sortie décidée à ``us_open + hold_minutes``. Filtres facultatifs, tous calculés avec des
informations connues AVANT la décision (aucun look-ahead) :

* ``gap`` : variation entre la dernière clôture de la séance précédente et le prix de décision
  (intègre la nuit, la matinée européenne et le pré-marché US, donc les news) ;
* ``premarket`` : variation sur les ``premarket_minutes`` précédant la décision ;
* ``vix`` : clôture du VIX de la veille (série journalière fournie de l'extérieur) ;
* ``weekdays`` : jours autorisés (0 = lundi).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from peabot.calendar import SessionWindow
from peabot.models import Bar
from peabot.strategy.base import Signal, SignalAction, StrategyContext


class OpenDriftParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    entry_offset_minutes: int = Field(-5, ge=-120, le=60)
    hold_minutes: int = Field(30, ge=1, le=240)
    premarket_minutes: int = Field(60, ge=1, le=240)
    gap_min: float | None = None
    gap_max: float | None = None
    premarket_min: float | None = None
    premarket_max: float | None = None
    vix_min: float | None = None
    vix_max: float | None = None
    weekdays: list[int] | None = None
    stop_pct: float = Field(0.01, gt=0, lt=0.5)


def features_at(
    bars: tuple[Bar, ...] | list[Bar],
    interval: timedelta,
    decision: datetime,
    prev_close: float | None,
    premarket_minutes: int,
) -> dict[str, float | None]:
    """Prix et indicateurs connus à l'instant ``decision`` (barres terminées uniquement)."""
    done = [b for b in bars if b.ts + interval <= decision]
    if not done:
        return {"price": None, "gap": None, "premarket": None}
    price = done[-1].close
    ref_t = decision - timedelta(minutes=premarket_minutes)
    ref = [b for b in done if b.ts + interval <= ref_t]
    return {
        "price": price,
        "gap": price / prev_close - 1 if prev_close else None,
        "premarket": price / ref[-1].close - 1 if ref else None,
    }


class OpenDrift:
    name = "open_drift"

    def __init__(self, params: OpenDriftParams | None = None, vix: pd.Series | None = None) -> None:
        self.p = params or OpenDriftParams()
        self.diagnostics: list[str] = []
        self.vix = vix.sort_index() if vix is not None else None
        self._prev_close: dict[str, float] = {}
        self._last_close: dict[str, float] = {}
        self._day: date | None = None
        self._decision: datetime | None = None
        self._exit_at: datetime | None = None
        self._decided: set[str] = set()
        self._exited: set[str] = set()

    def start_day(self, window: SessionWindow) -> None:
        # la dernière clôture vue la veille devient la référence du gap
        self._prev_close = dict(self._last_close)
        self._day = window.day
        self._decision = window.us_open + timedelta(minutes=self.p.entry_offset_minutes)
        self._exit_at = window.us_open + timedelta(minutes=self.p.hold_minutes)
        self._decided = set()
        self._exited = set()

    def _vix_prev(self) -> float | None:
        if self.vix is None or self._day is None:
            return None
        before = self.vix[self.vix.index < pd.Timestamp(self._day)]
        return float(before.iloc[-1]) if len(before) else None

    @staticmethod
    def _within(x: float | None, lo: float | None, hi: float | None) -> bool:
        if lo is None and hi is None:
            return True
        if x is None:
            return False
        return (lo is None or x >= lo) and (hi is None or x <= hi)

    def on_bar(self, ctx: StrategyContext) -> list[Signal]:
        assert self._decision is not None and self._exit_at is not None and self._day is not None
        bar, sym = ctx.bar, ctx.bar.symbol
        end = bar.ts + ctx.interval
        self._last_close[sym] = bar.close
        out: list[Signal] = []
        if ctx.position_qty > 0 and end >= self._exit_at and sym not in self._exited:
            self._exited.add(sym)
            out.append(
                Signal(
                    SignalAction.EXIT,
                    sym,
                    end,
                    bar.close,
                    reason=f"sortie temporelle (ouverture + {self.p.hold_minutes} min)",
                )
            )
        if sym in self._decided or end < self._decision:
            return out
        self._decided.add(sym)  # une seule décision par jour, à l'heure prévue
        if end >= self._exit_at:
            return out
        f = features_at(
            ctx.bars, ctx.interval, end, self._prev_close.get(sym), self.p.premarket_minutes
        )
        vix = self._vix_prev()
        p = self.p
        why = (
            f"gap={_pct(f['gap'])} prémarché={_pct(f['premarket'])} vix={vix} "
            f"jour={self._day.weekday()}"
        )
        ok = (
            self._within(f["gap"], p.gap_min, p.gap_max)
            and self._within(f["premarket"], p.premarket_min, p.premarket_max)
            and self._within(vix, p.vix_min, p.vix_max)
            and (p.weekdays is None or self._day.weekday() in p.weekdays)
        )
        if not ok or ctx.position_qty > 0 or ctx.order_pending or f["price"] is None:
            self.diagnostics.append(f"{sym}: pas d'entrée ({why})")
            return out
        price = float(f["price"])
        out.append(
            Signal(
                SignalAction.ENTER_LONG,
                sym,
                end,
                round(price, 4),
                round(price * (1 - p.stop_pct), 4),
                None,
                f"achat avant ouverture US ({why})",
            )
        )
        return out


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2%}"
