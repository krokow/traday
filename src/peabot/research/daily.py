"""Stratégies à faible fréquence (journalières) : la seule piste où des frais de ~0,8 % par
aller-retour ne détruisent pas tout, car on ne trade que quelques fois par an.

Méthode (pré-enregistrée, pour limiter le surapprentissage) :
* une liste fermée de règles classiques et PUBLIÉES, paramètres standards, aucun réglage sur les
  données ;
* signal calculé à la clôture du jour J avec les seules données jusqu'à J, exécution à la clôture
  de J+1 (aucun look-ahead) ;
* quantités entières, frais exacts du ``CostModel`` (barème + spread + slippage), cash non rémunéré
  (comme sur un PEA) ;
* évaluation sur plusieurs marchés et plusieurs décennies, dont des périodes POSTÉRIEURES à la
  publication des règles (vraiment hors échantillon).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import pandas as pd

from peabot.execution.costs import CostModel
from peabot.models import OrderType, Side, money, to_dec

Rule = Callable[[pd.Series], pd.Series]


# --- règles : renvoient l'exposition cible (0 ou 1) connue à la clôture de chaque jour ---------
def buy_hold(c: pd.Series) -> pd.Series:
    return pd.Series(1.0, index=c.index)


def sma_filter(n: int = 200, band: float = 0.0) -> Rule:
    """Investi si clôture > SMA(n) × (1 + band) ; sorti si < SMA(n) × (1 − band) (hystérésis)."""

    def rule(c: pd.Series) -> pd.Series:
        sma = c.rolling(n).mean()
        out = np.full(len(c), np.nan)
        state = 0.0
        for i, (px, m) in enumerate(zip(c.to_numpy(), sma.to_numpy(), strict=True)):
            if np.isnan(m):
                out[i] = 0.0
                continue
            if state == 0.0 and px > m * (1 + band):
                state = 1.0
            elif state == 1.0 and px < m * (1 - band):
                state = 0.0
            out[i] = state
        return pd.Series(out, index=c.index)

    return rule


def monthly(rule: Rule) -> Rule:
    """La décision n'est prise qu'au dernier jour de bourse de chaque mois (moins de trades)."""

    def r(c: pd.Series) -> pd.Series:
        raw = rule(c)
        idx = pd.DatetimeIndex(c.index)
        month_end = pd.Series(idx.to_period("M"), index=c.index)
        is_end = month_end != month_end.shift(-1)
        return raw.where(is_end).ffill().fillna(0.0)

    return r


def abs_momentum(lookback: int = 252) -> Rule:
    def rule(c: pd.Series) -> pd.Series:
        return (c / c.shift(lookback) - 1 > 0).astype(float)

    return rule


def sma_cross(fast: int = 50, slow: int = 200) -> Rule:
    def rule(c: pd.Series) -> pd.Series:
        f, s = c.rolling(fast).mean(), c.rolling(slow).mean()
        return ((f > s) & s.notna()).astype(float)

    return rule


def rsi(c: pd.Series, n: int = 2) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def rsi2_dip() -> Rule:
    """Connors : achat si RSI(2) < 10 et clôture > SMA200 ; sortie si clôture > SMA(5)."""

    def rule(c: pd.Series) -> pd.Series:
        r, s200, s5 = rsi(c, 2), c.rolling(200).mean(), c.rolling(5).mean()
        out = np.zeros(len(c))
        state = 0.0
        for i in range(len(c)):
            if state == 0.0 and r.iloc[i] < 10 and c.iloc[i] > s200.iloc[i]:
                state = 1.0
            elif state == 1.0 and c.iloc[i] > s5.iloc[i]:
                state = 0.0
            out[i] = state
        return pd.Series(out, index=c.index)

    return rule


RULES: dict[str, Rule] = {
    "Buy & hold (référence)": buy_hold,
    "Tendance 200 j (quotidien, marge 2 %)": sma_filter(200, 0.02),
    "Tendance 200 j (fin de mois)": monthly(sma_filter(200, 0.0)),
    "Momentum 12 mois (fin de mois)": monthly(abs_momentum(252)),
    "Croisement 50/200 j": sma_cross(50, 200),
    "Achat sur repli RSI(2) (Connors)": rsi2_dip(),
}


# --- moteur journalier -------------------------------------------------------------------
@dataclass(frozen=True)
class DailyResult:
    name: str
    start: str
    end: str
    years: float
    cagr: float
    max_dd: float
    vol: float
    sharpe: float
    calmar: float
    trades: int
    fees: float
    exposure: float
    final: float
    worst_year: float

    def row(self) -> dict[str, object]:
        return self.__dict__.copy()


def run_daily(
    close: pd.Series,
    rule: Rule,
    costs: CostModel,
    symbol: str,
    capital: float = 10_000.0,
    name: str = "",
) -> tuple[DailyResult, pd.Series]:
    """Signal à la clôture J (données ≤ J) → exécution à la clôture J+1, quantités entières.

    ``close`` doit être une série « dividendes réinvestis » (ETF capitalisant, ou
    ``total_return`` appliqué à un indice de prix).
    """
    c = close.dropna()
    target = rule(c).shift(1).fillna(0.0)  # décalage d'un jour : aucun look-ahead
    cash = Decimal(str(capital))
    qty = 0
    fees = Decimal("0")
    trades = 0
    eq = np.empty(len(c))
    for i, (px_f, tgt) in enumerate(zip(c.to_numpy(), target.to_numpy(), strict=True)):
        px = to_dec(float(px_f))
        if tgt >= 0.5 and qty == 0:
            ep = costs.execution_price(Side.BUY, px, 1, OrderType.MARKET)
            q = int(cash / (ep.price * Decimal("1.006")))
            while q > 0:
                ep = costs.execution_price(Side.BUY, px, q, OrderType.MARKET)
                fee = costs.commission(symbol, Side.BUY, ep.price * q)
                if ep.price * q + fee <= cash:
                    break
                q -= 1
            if q > 0:
                cash -= money(ep.price * q + fee)
                fees += fee
                qty = q
                trades += 1
        elif tgt < 0.5 and qty > 0:
            ep = costs.execution_price(Side.SELL, px, qty, OrderType.MARKET)
            fee = costs.commission(symbol, Side.SELL, ep.price * qty)
            cash += money(ep.price * qty - fee)
            fees += fee
            qty = 0
            trades += 1
        eq[i] = float(cash + px * qty)
    equity = pd.Series(eq, index=c.index)
    years = (c.index[-1] - c.index[0]).days / 365.25
    rets = equity.pct_change().dropna()
    cagr = (equity.iloc[-1] / capital) ** (1 / years) - 1 if years > 0 else 0.0
    dd = float((1 - equity / equity.cummax()).max())
    vol = float(rets.std() * np.sqrt(252))
    sharpe = float(rets.mean() / rets.std() * np.sqrt(252)) if rets.std() > 0 else 0.0
    yearly = equity.groupby(pd.DatetimeIndex(equity.index).year).last()
    yr = yearly.pct_change()
    yr.iloc[0] = yearly.iloc[0] / capital - 1
    res = DailyResult(
        name=name,
        start=str(c.index[0].date()),
        end=str(c.index[-1].date()),
        years=round(years, 1),
        cagr=float(cagr),
        max_dd=dd,
        vol=vol,
        sharpe=sharpe,
        calmar=float(cagr / dd) if dd > 0 else float("inf"),
        trades=trades,
        fees=float(fees),
        exposure=float((target >= 0.5).mean()),
        final=float(equity.iloc[-1]),
        worst_year=float(yr.min()),
    )
    return res, equity


def total_return(price: pd.Series, dividend_yield: float) -> pd.Series:
    """Indice de prix -> indice dividendes réinvestis (rendement constant, APPROXIMATION)."""
    growth = (1 + dividend_yield / 252) ** np.arange(len(price), dtype="float64")
    return pd.Series(price.to_numpy(dtype="float64") * growth, index=price.index)


def eur_proxy(index_close: pd.Series, eurusd_close: pd.Series) -> pd.Series:
    fx = eurusd_close.reindex(index_close.index.union(eurusd_close.index)).ffill()
    fx = fx.reindex(index_close.index)
    return (index_close / fx).dropna()


def run_dual_momentum(
    a: pd.Series,
    b: pd.Series,
    costs: CostModel,
    symbols: tuple[str, str],
    capital: float = 10_000.0,
    lookback: int = 252,
) -> tuple[DailyResult, pd.Series]:
    """Antonacci : fin de mois, détenir l'actif au meilleur rendement 12 mois s'il est > 0, sinon
    cash. Signal à la clôture J, exécution J+1. Changer d'actif = vente puis achat (frais x2)."""
    df = pd.concat({"a": a, "b": b}, axis=1).dropna()
    mom = df / df.shift(lookback) - 1
    best = np.where(mom["a"] >= mom["b"], 0, 1)
    pos = np.where(np.maximum(mom["a"], mom["b"]) > 0, best, -1)
    pos[mom.isna().any(axis=1).to_numpy()] = -1
    target = pd.Series(pos, index=df.index)
    month = pd.Series(pd.DatetimeIndex(df.index).to_period("M"), index=df.index)
    target = target.where(month != month.shift(-1)).ffill().fillna(-1).shift(1).fillna(-1)
    cash, held, qty = Decimal(str(capital)), -1, 0
    fees, trades = Decimal("0"), 0
    eq = np.empty(len(df))
    cols = ("a", "b")
    for i, tgt in enumerate(target.astype(int).to_numpy()):
        if tgt != held:
            if held >= 0 and qty > 0:
                px = to_dec(float(df[cols[held]].iloc[i]))
                ep = costs.execution_price(Side.SELL, px, qty)
                fee = costs.commission(symbols[held], Side.SELL, ep.price * qty)
                cash += money(ep.price * qty - fee)
                fees += fee
                trades += 1
                qty = 0
            held = int(tgt)
            if tgt >= 0:
                px = to_dec(float(df[cols[tgt]].iloc[i]))
                q = int(cash / (px * Decimal("1.006")))
                while q > 0:
                    ep = costs.execution_price(Side.BUY, px, q)
                    fee = costs.commission(symbols[tgt], Side.BUY, ep.price * q)
                    if ep.price * q + fee <= cash:
                        break
                    q -= 1
                if q > 0:
                    cash -= money(ep.price * q + fee)
                    fees += fee
                    trades += 1
                    qty = q
        val = cash + (to_dec(float(df[cols[held]].iloc[i])) * qty if held >= 0 else 0)
        eq[i] = float(val)
    equity = pd.Series(eq, index=df.index)
    years = (df.index[-1] - df.index[0]).days / 365.25
    rets = equity.pct_change().dropna()
    cagr = (equity.iloc[-1] / capital) ** (1 / years) - 1
    dd = float((1 - equity / equity.cummax()).max())
    yearly = equity.groupby(pd.DatetimeIndex(equity.index).year).last()
    yr = yearly.pct_change()
    yr.iloc[0] = yearly.iloc[0] / capital - 1
    res = DailyResult(
        "Dual momentum Nasdaq-100 / S&P 500 / cash",
        str(df.index[0].date()),
        str(df.index[-1].date()),
        round(years, 1),
        float(cagr),
        dd,
        float(rets.std() * np.sqrt(252)),
        float(rets.mean() / rets.std() * np.sqrt(252)),
        float(cagr / dd) if dd > 0 else float("inf"),
        trades,
        float(fees),
        float((target >= 0).mean()),
        float(equity.iloc[-1]),
        float(yr.min()),
    )
    return res, equity
