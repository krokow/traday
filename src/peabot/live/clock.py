"""Horloges : réelle (Europe/Paris) et simulée (rejeu accéléré, tests)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Protocol

from peabot.calendar import PARIS


class Clock(Protocol):
    def now(self) -> datetime: ...
    def sleep(self, seconds: float) -> None: ...


class RealClock:
    def now(self) -> datetime:
        return datetime.now(PARIS)

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds))


class SimClock:
    def __init__(self, start: datetime) -> None:
        self.t = start

    def now(self) -> datetime:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += timedelta(seconds=max(0.0, seconds))
