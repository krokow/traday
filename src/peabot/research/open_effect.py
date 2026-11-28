"""Étude statistique de « l'effet d'ouverture US » : est-ce que ça monte quand New York ouvre ?

Pour chaque séance tradable : prix de décision ``p0`` à ``us_open + entry_offset`` (ex. 15h25),
prix de sortie à ``us_open + h`` pour plusieurs horizons ``h``. Indicateurs, tous connus à 15h25 :
gap depuis la clôture précédente (17h25 la veille), pré-marché sur 60 min, VIX de la veille,
rendement de la veille sur la même fenêtre, jour de la semaine.

Tout est exprimé en points de base (1 pb = 0,01 %).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from peabot.calendar import TradingCalendar

HORIZONS = (5, 15, 30, 60, 115)
FEATURES = ("gap", "premarket", "vix", "prev_day", "weekday")


def _price_at(closes: pd.Series, ends: pd.DatetimeIndex, t: datetime) -> float | None:
    """Clôture de la dernière barre TERMINÉE à l'instant t (fin de barre <= t), même séance."""
    pos = int(ends.searchsorted(pd.Timestamp(t), side="right")) - 1
    if pos < 0:
        return None
    return float(closes.iloc[pos])


def day_table(
    bars: pd.DataFrame,
    calendar: TradingCalendar,
    vix: pd.Series | None = None,
    entry_offset: int = -5,
    horizons: Sequence[int] = HORIZONS,
    premarket_minutes: int = 60,
    interval: timedelta = timedelta(minutes=1),
    max_staleness: timedelta = timedelta(minutes=5),
) -> pd.DataFrame:
    """Une ligne par séance : rendements par horizon et indicateurs pré-décision."""
    if bars.empty:
        return pd.DataFrame()
    idx = pd.DatetimeIndex(bars.index)
    days = idx.tz_convert("Europe/Paris").date
    rows: list[dict[str, object]] = []
    prev_close: float | None = None
    prev_day_ret: float | None = None
    vix_sorted = vix.sort_index() if vix is not None else None
    for d in sorted(set(days)):
        sel = days == d
        g = bars[sel]
        ends = pd.DatetimeIndex(g.index) + interval
        w = calendar.window(d)
        if w is None:
            prev_close = float(g["close"].iloc[-1])
            continue
        t0 = w.us_open + timedelta(minutes=entry_offset)
        last_before = ends[ends <= pd.Timestamp(t0)]
        p0 = _price_at(g["close"], ends, t0)
        stale = len(last_before) == 0 or (pd.Timestamp(t0) - last_before[-1]) > max_staleness
        if p0 is None or stale:
            prev_close = float(g["close"].iloc[-1])
            continue
        row: dict[str, object] = {"day": d}
        for h in horizons:
            t1 = min(w.us_open + timedelta(minutes=h), w.force_exit)
            p1 = _price_at(g["close"], ends, t1)
            row[f"r{h}"] = (p1 / p0 - 1) * 1e4 if p1 else np.nan
        pre = _price_at(g["close"], ends, t0 - timedelta(minutes=premarket_minutes))
        row["gap"] = (p0 / prev_close - 1) * 1e4 if prev_close else np.nan
        row["premarket"] = (p0 / pre - 1) * 1e4 if pre else np.nan
        row["prev_day"] = prev_day_ret if prev_day_ret is not None else np.nan
        row["weekday"] = d.weekday()
        if vix_sorted is not None:
            before = vix_sorted[vix_sorted.index < pd.Timestamp(d)]
            row["vix"] = float(before.iloc[-1]) if len(before) else np.nan
        pexit = _price_at(g["close"], ends, w.force_exit)
        prev_day_ret = (pexit / p0 - 1) * 1e4 if pexit else None
        prev_close = pexit or float(g["close"].iloc[-1])
        rows.append(row)
    return pd.DataFrame(rows).set_index("day")


@dataclass(frozen=True)
class Stat:
    n: int
    mean_bps: float
    median_bps: float
    p_up: float
    std_bps: float
    t: float


def stat(x: pd.Series) -> Stat:
    x = x.dropna()
    n = len(x)
    if n < 2:
        return Stat(n, float("nan"), float("nan"), float("nan"), float("nan"), float("nan"))
    sd = float(x.std())
    return Stat(
        n,
        float(x.mean()),
        float(x.median()),
        float((x > 0).mean()),
        sd,
        float(x.mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0,
    )


def quintiles(t: pd.DataFrame, feature: str, target: str) -> pd.DataFrame:
    sub = t[[feature, target]].dropna()
    if feature == "weekday":
        groups = sub.groupby(feature)[target]
    else:
        q = pd.qcut(sub[feature], 5, labels=False, duplicates="drop")
        groups = sub.groupby(q)[target]
    rows = []
    for k, x in groups:
        s = stat(x)
        lo = float(sub.loc[x.index, feature].min())
        hi = float(sub.loc[x.index, feature].max())
        rows.append({"bucket": k, "de": lo, "à": hi, **s.__dict__})
    return pd.DataFrame(rows)


# --- règles apprises sur le passé (walk-forward analytique) -----------------------------
@dataclass(frozen=True)
class Rule:
    """Prend position (long) si ``feature`` est dans [lo, hi] ; ``side`` = +1 achat, -1 allègement."""

    name: str
    feature: str | None
    lo: float
    hi: float
    side: int

    def mask(self, t: pd.DataFrame) -> pd.Series:
        if self.feature is None:
            return pd.Series(True, index=t.index)
        x = t[self.feature]
        return (x >= self.lo) & (x <= self.hi)


def candidate_rules(train: pd.DataFrame, side: int) -> list[Rule]:
    """Règles simples d'analyste : toujours, ou un quintile extrême / médian d'un indicateur."""
    rules = [Rule("toujours", None, -np.inf, np.inf, side)]
    for f in ("gap", "premarket", "vix", "prev_day"):
        if f not in train:
            continue
        x = train[f].dropna()
        if len(x) < 50:
            continue
        q20, q40, q60, q80 = (float(x.quantile(q)) for q in (0.2, 0.4, 0.6, 0.8))
        rules += [
            Rule(f"{f} ≤ q20", f, -np.inf, q20, side),
            Rule(f"{f} ≤ q40", f, -np.inf, q40, side),
            Rule(f"{f} ≥ q60", f, q60, np.inf, side),
            Rule(f"{f} ≥ q80", f, q80, np.inf, side),
        ]
    return rules


@dataclass(frozen=True)
class WFRow:
    train_start: date
    test_start: date
    test_end: date
    rule: str
    horizon: int
    train_net_bps: float
    test_trades: int
    test_net_bps_mean: float
    test_net_bps_sum: float


def walk_forward_rules(
    t: pd.DataFrame,
    cost_bps: float,
    side: int = 1,
    train_days: int = 500,
    test_days: int = 125,
    horizons: Sequence[int] = HORIZONS,
    min_train_trades: int = 60,
) -> tuple[list[WFRow], pd.Series]:
    """Sélectionne sur l'entraînement la (règle, horizon) au meilleur gain net moyen, l'applique
    au test suivant. Retourne le détail et la série des gains nets hors échantillon (pb)."""
    rows: list[WFRow] = []
    oos: list[pd.Series] = []
    i = 0
    days = list(t.index)
    while i + train_days + test_days <= len(days):
        tr = t.iloc[i : i + train_days]
        te = t.iloc[i + train_days : i + train_days + test_days]
        best: tuple[float, Rule, int] | None = None
        for rule in candidate_rules(tr, side):
            m = rule.mask(tr)
            if m.sum() < min_train_trades:
                continue
            for h in horizons:
                net = (side * tr.loc[m, f"r{h}"] - cost_bps).mean()
                if best is None or net > best[0]:
                    best = (float(net), rule, h)
        if best is not None:
            _, rule, h = best
            m = rule.mask(te)
            g = (side * te.loc[m, f"r{h}"] - cost_bps).dropna()
            oos.append(g)
            rows.append(
                WFRow(
                    tr.index[0],
                    te.index[0],
                    te.index[-1],
                    rule.name,
                    h,
                    best[0],
                    len(g),
                    float(g.mean()) if len(g) else 0.0,
                    float(g.sum()),
                )
            )
        i += test_days
    series = pd.concat(oos) if oos else pd.Series(dtype="float64")
    return rows, series
