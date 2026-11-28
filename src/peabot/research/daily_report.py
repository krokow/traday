"""Téléchargement des historiques journaliers, étude comparative et signal du jour."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.research.daily import (
    RULES,
    eur_proxy,
    run_daily,
    run_dual_momentum,
    total_return,
)

TICKERS = {
    "PUST.PA": "PUST.PA",
    "PSP5.PA": "PSP5.PA",
    "NDX": "^NDX",
    "GSPC": "^GSPC",
    "EURUSD_X": "EURUSD=X",
}
# rendements de dividende moyens approximatifs (indices de prix -> dividendes réinvestis)
DIV_NDX, DIV_SPX_EUR, DIV_SPX_LONG = 0.008, 0.019, 0.03


def download_daily(folder: str | Path) -> dict[str, int]:
    import yfinance as yf

    out = {}
    Path(folder).mkdir(parents=True, exist_ok=True)
    for name, t in TICKERS.items():
        df = yf.Ticker(t).history(period="max", interval="1d", auto_adjust=False)
        df = df[["Open", "High", "Low", "Close", "Adj Close", "Volume"]]
        df.index = pd.DatetimeIndex(df.index.date)
        df.to_csv(Path(folder) / f"{name}.csv")
        out[name] = len(df)
    return out


def _close(folder: str | Path, name: str) -> pd.Series:
    df = pd.read_csv(Path(folder) / f"{name}.csv", index_col=0, parse_dates=True)
    return df["Close"].astype("float64").dropna()


def datasets(folder: str | Path) -> dict[str, tuple[pd.Series, str]]:
    def c(n: str) -> pd.Series:
        return _close(folder, n)

    fx = c("EURUSD_X")
    return {
        "PUST réel 2014→": (c("PUST.PA"), "PUST.PA"),
        "PSP5 réel 2014→": (c("PSP5.PA"), "PSP5.PA"),
        "Nasdaq-100 EUR 2003→": (
            total_return(eur_proxy(c("NDX"), fx).loc["2003-12-01":], DIV_NDX),
            "PUST.PA",
        ),
        "S&P 500 EUR 2003→": (
            total_return(eur_proxy(c("GSPC"), fx).loc["2003-12-01":], DIV_SPX_EUR),
            "PSP5.PA",
        ),
        "Nasdaq-100 USD 1985→": (total_return(c("NDX"), DIV_NDX), "PUST.PA"),
        "S&P 500 USD 1950→": (total_return(c("GSPC").loc["1950":], DIV_SPX_LONG), "PSP5.PA"),
        "S&P 500 USD 2008→ (après publication)": (
            total_return(c("GSPC").loc["2008":], 0.02),
            "PSP5.PA",
        ),
    }


def study(cfg: AppConfig, folder: str | Path) -> pd.DataFrame:
    cm = CostModel(cfg.fees, cfg.instruments)
    rows = []
    for dname, (c, sym) in datasets(folder).items():
        for rname, rule in RULES.items():
            r, _ = run_daily(c, rule, cm, sym, name=rname)
            rows.append({"données": dname, **r.row()})
    ds = datasets(folder)
    pairs = {
        "PUST réel 2014→": (ds["PUST réel 2014→"][0], ds["PSP5 réel 2014→"][0]),
        "Nasdaq-100 EUR 2003→": (ds["Nasdaq-100 EUR 2003→"][0], ds["S&P 500 EUR 2003→"][0]),
        "Nasdaq-100 USD 1985→": (
            ds["Nasdaq-100 USD 1985→"][0],
            total_return(_close(folder, "GSPC").loc["1985-10-01":], 0.025),
        ),
    }
    for dname, (a, b) in pairs.items():
        r, _ = run_dual_momentum(a, b, cm, ("PUST.PA", "PSP5.PA"))
        rows.append({"données": dname, **r.row()})
    return pd.DataFrame(rows)


def study_report(df: pd.DataFrame, fees_profile: str) -> str:
    L = [
        "# Stratégies à faible fréquence — étude comparative nette de frais",
        "",
        f"Barème : « {fees_profile} ». Signal à la clôture J, exécution à la clôture J+1, quantités "
        "entières, cash non rémunéré (PEA), dividendes réinvestis (ETF capitalisants ; indices : "
        "rendement de dividende constant, approximation). Règles **pré-enregistrées** et publiées, "
        "paramètres standards, aucun réglage sur ces données.",
        "",
    ]
    wins = 0
    cells = 0
    for dname, g in df.groupby("données", sort=False):
        bh = g[g["name"].str.startswith("Buy & hold")]
        L += [
            f"## {dname}",
            "",
            "| Stratégie | Rendement annuel | Pire chute | Sharpe | Pire année | Trades | Frais |",
            "|---|---|---|---|---|---|---|",
        ]
        for _, r in g.iterrows():
            L.append(
                f"| {r['name']} | {r['cagr']:.2%} | −{r['max_dd']:.1%} | {r['sharpe']:.2f} | "
                f"{r['worst_year']:+.1%} | {r['trades']} | {r['fees']:,.0f} € |".replace(",", " ")
            )
        if len(bh):
            b = bh.iloc[0]
            others = g[~g["name"].str.startswith("Buy & hold")]
            cells += len(others)
            wins += int((others["cagr"] > b["cagr"]).sum())
        L.append("")
    L += [
        "## Verdict",
        "",
        f"* Combinaisons stratégie × données battant le buy & hold en rendement : **{wins} sur "
        f"{cells}**.",
        "* Les filtres de tendance (200 jours, momentum 12 mois) réduisent nettement la pire chute "
        "(souvent de moitié) au prix de 1 à 6 points de rendement annuel ; sur 2014 → 2026 (marché "
        "haussier avec rebonds rapides), ils coûtent cher.",
        "* L'achat sur repli et les rotations fréquentes sont détruits par les frais.",
        "* **Conclusion : la stratégie qui a le mieux marché, nette de frais, est d'acheter et de "
        "garder l'ETF** (idéalement par versements réguliers). Le momentum 12 mois en fin de mois "
        "est le seul filtre raisonnable pour qui veut limiter les krachs (≈ 1 à 5 trades par an).",
        "* Le passé ne garantit rien : un marché peut baisser durablement (Nasdaq −82 % entre 2000 "
        "et 2002, 15 ans pour revenir à son sommet).",
        "",
    ]
    return "\n".join(L)


@dataclass(frozen=True)
class DailySignal:
    symbol: str
    date: str
    close: float
    momentum_12m: float | None
    momentum_invested: bool
    sma200: float | None
    above_sma200: bool


def daily_signal(folder: str | Path, symbol: str = "PUST.PA") -> DailySignal:
    """État des filtres à la dernière clôture connue (aucune exécution : information seulement)."""
    c = _close(folder, symbol)
    mom = c / c.shift(252) - 1
    sma = c.rolling(200).mean()
    periods = pd.DatetimeIndex(c.index).to_period("M")
    done = c.index[periods < periods[-1]]  # mois terminés uniquement
    me = done[-1] if len(done) else c.index[-1]  # dernier jour du dernier mois terminé
    mom_me = mom.loc[me]
    state = bool(not pd.isna(mom_me) and mom_me > 0)
    return DailySignal(
        symbol,
        str(c.index[-1].date()),
        float(c.iloc[-1]),
        None if pd.isna(mom_me) else float(mom_me),
        state,
        None if pd.isna(sma.iloc[-1]) else float(sma.iloc[-1]),
        bool(c.iloc[-1] > sma.iloc[-1]) if not pd.isna(sma.iloc[-1]) else False,
    )
