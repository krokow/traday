"""Fournisseur de rejeu : sert des barres enregistrées comme si elles arrivaient en direct."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from peabot.data.provider import DataError, Quote, interval_to_timedelta
from peabot.live.clock import Clock


class ReplayProvider:
    """Ne renvoie que les barres TERMINÉES à l'instant ``clock.now()`` (pas de futur)."""

    name = "replay"

    def __init__(
        self,
        bars: dict[str, pd.DataFrame],
        clock: Clock,
        interval: str = "1m",
        outages: list[tuple[datetime, datetime]] | None = None,
    ) -> None:
        self.bars = bars
        self.clock = clock
        self.step = interval_to_timedelta(interval)
        self.outages = outages or []

    def fetch_bars(
        self, symbol: str, start: datetime, end: datetime, interval: str = "1m"
    ) -> pd.DataFrame:
        now = self.clock.now()
        if any(a <= now < b for a, b in self.outages):
            raise DataError("coupure simulée")
        df = self.bars.get(symbol)
        if df is None:
            return pd.DataFrame()
        limit = min(end, now)
        idx = pd.DatetimeIndex(df.index)
        return df.loc[(idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(limit - self.step))]

    def get_quote(self, symbol: str) -> Quote | None:
        return None
