"""Construction et validation du proxy « ETF PEA » à partir de l'historique HistData (1 min).

``proxy_EUR = k × indice_USD / EURUSD`` minute par minute. ``k`` est calé pour que le niveau
ressemble à celui de l'ETF (il n'influence que l'arrondi des quantités, pas les rendements).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import time

import numpy as np
import pandas as pd

from peabot.calendar import PARIS
from peabot.data.store import BarStore

log = logging.getLogger(__name__)

PROXY_MAP = {"PSP5.PA": "SPXUSD", "ESE.PA": "SPXUSD", "PUST.PA": "NSXUSD"}
# niveaux approximatifs observés fin novembre 2026 (seulement pour l'échelle)
DEFAULT_LEVEL = {"PSP5.PA": 58.0, "ESE.PA": 33.7, "PUST.PA": 97.0}
# fenêtre conservée (heure de Paris) : couvre 13h00 → 17h35 en toutes saisons
KEEP_FROM, KEEP_TO = time(13, 0), time(17, 35)


def make_proxy(idx: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    """Barres EUR non mises à l'échelle (indice USD / EURUSD), fenêtre Paris utile uniquement."""
    paris = pd.DatetimeIndex(idx.index).tz_convert(PARIS)
    keep = (paris.time >= KEEP_FROM) & (paris.time < KEEP_TO) & (paris.day_of_week < 5)
    idx = idx[keep]
    rate = fx["close"].reindex(fx.index.union(idx.index)).ffill(limit=10).reindex(idx.index)
    ok = rate.notna() & (rate > 0)
    idx, rate = idx[ok], rate[ok]
    out = idx[["open", "high", "low", "close"]].div(rate, axis=0)
    out["volume"] = idx["volume"]
    return out


@dataclass(frozen=True)
class ProxyBuildReport:
    symbol: str
    days: int
    bars: int
    scale: float


def build_proxy(
    index_series: dict[str, pd.DataFrame],
    fx: pd.DataFrame,
    store: BarStore,
    symbols: list[str],
    real_store: BarStore | None = None,
) -> list[ProxyBuildReport]:
    reports = []
    for sym in symbols:
        raw = make_proxy(index_series[PROXY_MAP[sym]], fx)
        if raw.empty:
            reports.append(ProxyBuildReport(sym, 0, 0, 0.0))
            continue
        scale = _scale(raw, sym, real_store)
        out = raw.copy()
        for c in ["open", "high", "low", "close"]:
            out[c] = out[c] * scale
        n = store.upsert(sym, "1m", out, "proxy_histdata")
        ndays = len(set(pd.DatetimeIndex(out.index).tz_convert(PARIS).date))
        reports.append(ProxyBuildReport(sym, ndays, n, scale))
        log.info("proxy construit", extra={"symbol": sym, "days": ndays, "bars": n})
    return reports


def _scale(raw: pd.DataFrame, sym: str, real: BarStore | None) -> float:
    if real is not None:
        r = real.load(sym, "1m")
        common = r.index.intersection(raw.index)
        if len(common) > 100:
            return float(np.median(r.loc[common, "close"] / raw.loc[common, "close"]))
    last = float(raw["close"].iloc[-1])
    return DEFAULT_LEVEL.get(sym, last) / last


@dataclass(frozen=True)
class ProxyValidation:
    symbol: str
    days: int
    minutes: int
    corr_1m: float  # corrélation des rendements 1 min
    corr_open_move: float  # corrélation des rendements 15h25 → 15h45 (jour par jour)
    tracking_bps: float  # écart-type de la différence de rendement 15h25 → 15h45 (bps)
    beta_open_move: float


def validate_proxy(proxy: pd.DataFrame, real: pd.DataFrame, symbol: str) -> ProxyValidation | None:
    """Compare proxy et vraies barres Yahoo sur leur période commune (15h15 → 17h30)."""
    common = proxy.index.intersection(real.index)
    if len(common) < 200:
        return None
    paris = pd.DatetimeIndex(common).tz_convert(PARIS)
    mask = (paris.time >= time(15, 15)) & (paris.time < time(17, 30))
    common = common[mask]
    p, r = proxy.loc[common, "close"], real.loc[common, "close"]
    days = pd.DatetimeIndex(common).tz_convert(PARIS).date
    rp = p.groupby(days).pct_change()
    rr = r.groupby(days).pct_change()
    ok = rp.notna() & rr.notna()
    c1 = float(np.corrcoef(rp[ok], rr[ok])[0, 1])
    moves = []
    for d in sorted(set(days)):
        sel = days == d
        pp, rrr = p[sel], r[sel]
        t = pd.DatetimeIndex(pp.index).tz_convert(PARIS).time
        a = (t >= time(15, 20)) & (t < time(15, 25))
        b = (t >= time(15, 40)) & (t < time(15, 45))
        if a.any() and b.any():
            moves.append(
                (pp[b].iloc[-1] / pp[a].iloc[-1] - 1, rrr[b].iloc[-1] / rrr[a].iloc[-1] - 1)
            )
    if len(moves) < 5:
        return None
    m = np.array(moves)
    c2 = float(np.corrcoef(m[:, 0], m[:, 1])[0, 1])
    te = float(np.std(m[:, 0] - m[:, 1]) * 10_000)
    beta = float(np.polyfit(m[:, 0], m[:, 1], 1)[0])
    return ProxyValidation(symbol, len(set(days)), len(common), c1, c2, te, beta)
