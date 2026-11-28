"""Fournisseur de données synthétiques déterministes (tests, démonstrations).

Ne JAMAIS interpréter un résultat obtenu sur ces données comme une information de marché.
"""

from __future__ import annotations

import zlib
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

from peabot.calendar import PARIS
from peabot.data.provider import DataError, Quote, empty_bars

BASE_PRICES = {"PSP5.PA": 58.0, "PUST.PA": 97.0, "ESE.PA": 33.7}


class SyntheticProvider:
    """Marche aléatoire log-normale minute par minute, 09:00–17:30 Paris, jours ouvrés.

    ``missing_prob`` retire aléatoirement des minutes (simule les minutes sans transaction).
    ``fail`` permet d'injecter des pannes (pour tester la reprise sur erreur).
    """

    name = "synthetic"

    def __init__(
        self,
        seed: int = 42,
        vol_per_min: float = 0.0006,
        drift_per_min: float = 0.0,
        missing_prob: float = 0.0,
        fail: Callable[[str, datetime, datetime], bool] | None = None,
    ) -> None:
        self.seed = seed
        self.vol = vol_per_min
        self.drift = drift_per_min
        self.missing_prob = missing_prob
        self.fail = fail
        self.calls = 0

    def _day(self, symbol: str, d: date) -> pd.DataFrame:
        if d.weekday() >= 5:
            return empty_bars()
        key = zlib.crc32(f"{symbol}|{d.isoformat()}|{self.seed}".encode())
        rng = np.random.default_rng(key)
        start = datetime.combine(d, time(9, 0), tzinfo=PARIS)
        n = 510
        idx = pd.date_range(start, periods=n, freq="1min").tz_convert("UTC")
        base = BASE_PRICES.get(symbol, 50.0) * float(np.exp(rng.normal(0, 0.02)))
        rets = rng.normal(self.drift, self.vol, n)
        close = base * np.exp(np.cumsum(rets))
        open_ = np.concatenate([[base], close[:-1]])
        wig = np.abs(rng.normal(0, self.vol / 2, n)) * close
        high = np.maximum(open_, close) + wig
        low = np.minimum(open_, close) - wig
        vol = rng.integers(50, 2000, n).astype("float64")
        df = pd.DataFrame(
            {"open": open_, "high": high, "low": low, "close": close, "volume": vol},
            index=pd.DatetimeIndex(idx, name="ts"),
        )
        if self.missing_prob > 0:
            keep = rng.random(n) >= self.missing_prob
            df = df[keep]
        return df

    def fetch_bars(
        self, symbol: str, start: datetime, end: datetime, interval: str = "1m"
    ) -> pd.DataFrame:
        self.calls += 1
        if self.fail is not None and self.fail(symbol, start, end):
            raise DataError(f"panne simulée {symbol}")
        if interval != "1m":
            raise DataError("SyntheticProvider ne fournit que du 1m")
        frames = []
        d = start.astimezone(PARIS).date()
        last = end.astimezone(PARIS).date()
        while d <= last:
            frames.append(self._day(symbol, d))
            d += timedelta(days=1)
        frames = [f for f in frames if not f.empty]
        if not frames:
            return empty_bars()
        df = pd.concat(frames)
        return df.loc[(df.index >= start) & (df.index < end)]

    def get_quote(self, symbol: str) -> Quote | None:
        return None
