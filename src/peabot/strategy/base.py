"""Interface ``Strategy`` : reçoit des barres CLÔTURÉES, renvoie des signaux.

Garantie anti look-ahead : le contexte ne contient que les barres déjà terminées
(jusqu'à la barre courante incluse). Un signal émis à la clôture de la barre t est exécuté
au plus tôt à l'ouverture de la barre t+1 par le cœur de session.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from peabot.calendar import SessionWindow
from peabot.models import Bar


class SignalAction(StrEnum):
    ENTER_LONG = "ENTER_LONG"
    EXIT = "EXIT"


@dataclass(frozen=True)
class Signal:
    action: SignalAction
    symbol: str
    ts: datetime
    reference: float
    stop: float | None = None
    target_r: float | None = None
    reason: str = ""


@dataclass(frozen=True)
class StrategyContext:
    bar: Bar
    bars: tuple[Bar, ...]  # barres du jour pour ce symbole, jusqu'à ``bar`` incluse
    window: SessionWindow
    interval: timedelta
    position_qty: int
    entries_today: int
    order_pending: bool


class Strategy(Protocol):
    name: str
    diagnostics: list[str]

    def start_day(self, window: SessionWindow) -> None: ...

    def on_bar(self, ctx: StrategyContext) -> list[Signal]: ...
