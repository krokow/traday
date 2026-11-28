"""Rapport Markdown de l'étude « effet d'ouverture US »."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import numpy as np
import pandas as pd

from peabot.backtest.report import BIASES
from peabot.calendar import TradingCalendar
from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.research.open_effect import HORIZONS, day_table, quintiles, stat, walk_forward_rules

FEATURE_LABELS = {
    "gap": "Gap depuis la clôture précédente (pb)",
    "premarket": "Mouvement dans l'heure précédant la décision (pb)",
    "vix": "VIX de la veille",
    "prev_day": "Rendement de la veille 15h25 → 17h25 (pb)",
    "weekday": "Jour de la semaine (0 = lundi)",
}


def default_costs(cfg: AppConfig, symbol: str, notional: float = 5000.0) -> list[tuple[str, float]]:
    """Coûts aller-retour en pb : nul, spread+slippage seuls, barème complet de la config."""
    cm = CostModel(cfg.fees, cfg.instruments)
    ref = Decimal("100")
    q = int(notional / 100)
    full = float(cm.round_trip_cost(symbol, ref, q)) / (q * 100) * 1e4
    friction = cfg.fees.spread_bps + 2 * cfg.fees.slippage_bps
    return [
        ("sans aucun coût", 0.0),
        (f"0 € de courtage, spread + slippage seuls ({friction:.0f} pb)", friction),
        (f"barème « {cfg.fees.profile} » complet ({full:.0f} pb pour ~{notional:.0f} €)", full),
    ]


def open_effect_report(
    cfg: AppConfig,
    bars: pd.DataFrame,
    symbol: str,
    vix: pd.Series | None,
    cost_bps: Sequence[float] | None,
    data_note: str,
) -> str:
    cal = TradingCalendar(cfg.calendar, cfg.window)
    offset = int(cfg.strategy.params.get("entry_offset_minutes", -5))
    t = day_table(bars, cal, vix, entry_offset=offset)
    if t.empty:
        return "# Effet d'ouverture US\n\nAucune donnée.\n"
    costs = [(f"{c:g} pb", float(c)) for c in cost_bps] if cost_bps else default_costs(cfg, symbol)
    hh = f"{offset:+d} min"
    L = [
        f"# Effet d'ouverture US — {symbol}",
        "",
        f"> {data_note}",
        "",
        f"Séances : {len(t)} ({t.index[0]} → {t.index[-1]}). Décision à l'ouverture US {hh} "
        "(15h25 en temps normal) ; rendements exprimés en points de base (1 pb = 0,01 %).",
        "",
        "## 1. Est-ce que ça monte à l'ouverture ? (sans condition)",
        "",
        "| Achat à la décision, revente à | Séances | P(hausse) | Moyenne | Médiane | Écart-type | t |",
        "|---|---|---|---|---|---|---|",
    ]
    for h in HORIZONS:
        s = stat(t[f"r{h}"])
        L.append(
            f"| ouverture + {h} min | {s.n} | {s.p_up:.1%} | {s.mean_bps:+.2f} | "
            f"{s.median_bps:+.2f} | {s.std_bps:.0f} | {s.t:+.2f} |"
        )
    L += ["", "Un |t| < 2 signifie que la moyenne n'est pas distinguable de zéro.", ""]
    L += ["## 2. Selon les indicateurs connus avant la décision", ""]
    for target in ("r5", "r30"):
        L += [f"### Cible : ouverture + {target[1:]} min", ""]
        for f in ("gap", "premarket", "vix", "prev_day", "weekday"):
            if f not in t or t[f].dropna().empty:
                continue
            q = quintiles(t, f, target)
            L += [
                f"**{FEATURE_LABELS[f]}** (corrélation {t[f].corr(t[target]):+.3f})",
                "",
                "| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |",
                "|---|---|---|---|---|---|---|",
            ]
            for _, r in q.iterrows():
                L.append(
                    f"| {int(r['bucket'])} | {r['de']:.1f} | {r['à']:.1f} | {int(r['n'])} | "
                    f"{r['mean_bps']:+.2f} | {r['p_up']:.1%} | {r['t']:+.2f} |"
                )
            L.append("")
    L += [
        "Avec ~50 cases testées, 2 ou 3 |t| > 2 apparaissent par simple hasard : seuls des écarts "
        "**monotones** (qui croissent régulièrement d'un groupe à l'autre) et **confirmés hors "
        "échantillon** (section 3) méritent attention.",
        "",
        "## 3. Règles d'analyste apprises sur le passé (walk-forward)",
        "",
        "Pour chaque fenêtre : sur 500 séances d'entraînement, choix de la meilleure combinaison "
        "(règle × horizon) parmi « toujours » ou un quintile extrême d'un indicateur ; application "
        "telle quelle aux 125 séances suivantes. Seuls ces résultats hors échantillon comptent.",
        "",
        "| Sens | Coûts aller-retour | Trades hors échantillon | Gain net moyen (pb) | t | Total (pb) |",
        "|---|---|---|---|---|---|",
    ]
    verdict_rows = []
    for side, label in (
        (1, "achat avant l'ouverture"),
        (-1, "allègement : vendre avant, racheter après"),
    ):
        for cl, c in costs:
            _, oos = walk_forward_rules(t, c, side=side)
            n = len(oos)
            tt = float(oos.mean() / (oos.std() / np.sqrt(n))) if n > 1 and oos.std() > 0 else 0.0
            mean = float(oos.mean()) if n else 0.0
            L.append(f"| {label} | {cl} | {n} | {mean:+.2f} | {tt:+.2f} | {oos.sum():+.0f} |")
            verdict_rows.append((label, cl, c, mean, tt, n))
    best = max(abs(stat(t[f"r{h}"]).mean_bps) for h in HORIZONS)
    full = costs[-1][1]
    L += [
        "",
        "## Verdict",
        "",
        f"* Sans condition, l'ouverture US ne monte pas plus souvent qu'elle ne baisse : "
        f"|moyenne| ≤ {best:.1f} pb quel que soit l'horizon.",
        f"* Les meilleurs groupes conditionnels valent quelques pb, à comparer à ~{full:.0f} pb de "
        "coûts aller-retour : il faudrait un avantage **10 à 20 fois plus grand** pour couvrir les frais.",
    ]
    zero = [v for v in verdict_rows if v[2] == 0.0]
    if zero and all(v[4] < 2 for v in zero):
        L.append(
            "* **Même sans aucun coût**, aucune règle apprise sur le passé ne gagne de façon "
            "significative hors échantillon (t < 2)."
        )
    if all(v[3] < 0 for v in verdict_rows if v[2] > 0):
        L.append("* **Avec des coûts réalistes, toutes les variantes perdent hors échantillon.**")
    L += [
        "",
        "## Biais et limites",
        "",
        *[f"* {b}" for b in BIASES],
        "* **Proxy** : indice CFD / EURUSD, pas le carnet de l'ETF à Paris (voir `peabot proxy-validate`).",
        "",
    ]
    return "\n".join(L)
