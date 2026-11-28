"""Interface ``DataProvider`` et normalisation des barres OHLCV.

Convention : DataFrame indexé par ``ts`` (début de barre, tz UTC), colonnes
``open, high, low, close, volume`` en float.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, runtime_checkable

import numpy as np
import pandas as pd

from peabot.models import Bar

COLUMNS = ["open", "high", "low", "close", "volume"]


class DataError(RuntimeError):
    """Erreur de récupération de données (réseau, réponse vide inattendue...)."""


@dataclass(frozen=True)
class Quote:
    symbol: str
    ts: datetime
    last: float
    bid: float | None = None
    ask: float | None = None


@runtime_checkable
class DataProvider(Protocol):
    name: str

    def fetch_bars(
        self, symbol: str, start: datetime, end: datetime, interval: str = "1m"
    ) -> pd.DataFrame:
        """Barres dont le début est dans [start, end). Lève ``DataError`` en cas d'échec."""
        ...

    def get_quote(self, symbol: str) -> Quote | None:
        """Dernier cours connu (bid/ask si disponibles), ou None."""
        ...


def interval_to_timedelta(interval: str) -> timedelta:
    units = {"m": "minutes", "h": "hours", "d": "days"}
    n, u = int(interval[:-1]), interval[-1]
    if u not in units:
        raise ValueError(f"intervalle non supporté : {interval}")
    return timedelta(**{units[u]: n})


def empty_bars() -> pd.DataFrame:
    idx = pd.DatetimeIndex([], tz="UTC", name="ts")
    return pd.DataFrame({c: pd.Series(dtype="float64") for c in COLUMNS}, index=idx)


def normalize_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Uniformise colonnes/fuseau et élimine les lignes incohérentes.

    Retourne (df_propre, nb_lignes_rejetées).
    """
    if df is None or df.empty:
        return empty_bars(), 0
    out = df.rename(columns={c: c.lower() for c in df.columns})
    missing = [c for c in COLUMNS if c not in out.columns]
    if missing:
        raise DataError(f"colonnes manquantes : {missing}")
    out = out[COLUMNS].astype("float64")
    idx = pd.DatetimeIndex(out.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    out.index = idx.rename("ts")
    out = out[~out.index.duplicated(keep="last")].sort_index()
    n0 = len(out)
    vals = out[["open", "high", "low", "close"]]
    ok = np.isfinite(out.to_numpy()).all(axis=1)
    ok &= (vals > 0).all(axis=1).to_numpy()
    ok &= (out["high"] >= out[["open", "close", "low"]].max(axis=1)).to_numpy()
    ok &= (out["low"] <= out[["open", "close", "high"]].min(axis=1)).to_numpy()
    ok &= (out["volume"] >= 0).to_numpy()
    clean = out[ok]
    return clean, n0 - len(clean)


def df_to_bars(symbol: str, df: pd.DataFrame) -> list[Bar]:
    arr = df[COLUMNS].to_numpy(dtype="float64")
    return [
        Bar(symbol, ts.to_pydatetime(), float(o), float(h), float(lo), float(c), float(v))
        for ts, (o, h, lo, c, v) in zip(df.index, arr, strict=True)
    ]
