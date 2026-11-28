"""Rapports Markdown honnêtes : chiffres nets de coûts, benchmarks, verdict et biais."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date

from peabot.backtest.benchmarks import BenchResult
from peabot.backtest.metrics import Metrics
from peabot.backtest.walkforward import SensitivityRow, WalkForwardResult

MIN_TRADES_SIGNIFICANT = 30

BIASES = [
    "**Surapprentissage** : les paramètres et la stratégie ont été choisis par un humain qui connaît "
    "l'historique récent ; le walk-forward limite mais n'élimine pas ce biais.",
    "**Survivorship / sélection** : les ETF étudiés ont été choisis aujourd'hui, a posteriori.",
    "**Données limitées** : yfinance (non officiel) ne fournit que ~30 jours de 1 min (8 jours par requête) ; minutes sans "
    "transaction absentes ; pas de carnet d'ordres ; données temps réel retardées (~15 min).",
    "**Exécution simulée** : spread supposé constant, pas de file d'attente, pas d'impact de marché, "
    "pas de rejet du courtier, pas de latence réelle. Le réel sera moins favorable.",
    "**Période courte** : une poignée de semaines ne couvre pas les régimes de marché "
    "(krach, forte volatilité, tendance baissière longue).",
    "**Frais à vérifier** : les barèmes de la config sont des valeurs par défaut « À VÉRIFIER ».",
]


def _f(x: float | None, nd: int = 2, suffix: str = "") -> str:
    if x is None:
        return "n/a"
    if math.isinf(x):
        return "∞"
    return f"{x:,.{nd}f}{suffix}".replace(",", " ")


def metrics_table(m: Metrics) -> str:
    rows = [
        ("Capital initial", _f(m.initial_capital, 2, " €")),
        ("Capital final", _f(m.final_equity, 2, " €")),
        ("P&L net (tous coûts inclus)", _f(m.net_pnl, 2, " €")),
        ("Rendement net", _f(m.net_return_pct, 3, " %")),
        ("Drawdown max", _f(m.max_drawdown_pct, 3, " %")),
        ("Profit factor", _f(m.profit_factor, 2)),
        ("Espérance / trade", _f(m.expectancy, 2, " €")),
        ("Taux de réussite", _f(None if m.win_rate is None else m.win_rate * 100, 1, " %")),
        ("Nombre de trades", str(m.n_trades)),
        ("Jours simulés", str(m.n_days)),
        ("Frais de courtage cumulés", _f(m.total_fees, 2, " €")),
        ("Coût du spread cumulé", _f(m.total_spread, 2, " €")),
        ("Coût du slippage cumulé", _f(m.total_slippage, 2, " €")),
        ("P&L brut avant coûts", _f(m.gross_pnl_before_costs, 2, " €")),
    ]
    return "| Métrique | Valeur |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)


def bench_table(bench: Sequence[BenchResult]) -> str:
    lines = ["| Benchmark | P&L net | Rendement | Trades | Coûts |", "|---|---|---|---|---|"]
    for b in bench:
        lines.append(
            f"| {b.name} | {_f(b.net_pnl, 2, ' €')} | {_f(b.net_return_pct, 3, ' %')} "
            f"| {b.n_trades} | {_f(b.total_costs, 2, ' €')} |"
        )
    return "\n".join(lines)


def verdict(m: Metrics, bench: Sequence[BenchResult] = ()) -> list[str]:
    out: list[str] = []
    if m.n_trades == 0:
        out.append("Aucun trade sur la période : rien ne peut être conclu sur la stratégie.")
        return out
    if m.n_trades < MIN_TRADES_SIGNIFICANT:
        out.append(
            f"**Échantillon trop petit** ({m.n_trades} trades < {MIN_TRADES_SIGNIFICANT}) : "
            "les chiffres ci-dessus ne sont PAS statistiquement significatifs."
        )
    if m.net_pnl <= 0:
        out.append("**La stratégie ne bat pas ses coûts sur cet échantillon** (P&L net ≤ 0).")
        if m.gross_pnl_before_costs > 0:
            out.append(
                "Le P&L brut est positif mais les coûts (frais + spread + slippage) l'absorbent "
                "entièrement."
            )
    else:
        out.append(
            "P&L net positif sur cet échantillon. Ce n'est PAS une preuve de rentabilité future."
        )
    for b in bench:
        if b.name.startswith("cash"):
            continue
        rel = "fait mieux que" if m.net_pnl > b.net_pnl else "fait moins bien que"
        out.append(f"La stratégie {rel} le benchmark « {b.name} » ({_f(b.net_pnl, 2, ' €')}).")
        if m.net_pnl > b.net_pnl and b.net_pnl < 0:
            out.append(
                f"Attention : « {b.name} » est négatif sur la période. Le battre en restant "
                "surtout en cash n'est pas un mérite de la stratégie."
            )
    return out


def backtest_report(
    title: str,
    m: Metrics,
    bench: Sequence[BenchResult],
    days: Sequence[date],
    skipped: dict[str, str],
    data_note: str,
) -> str:
    lines = [f"# {title}", "", f"> {data_note}", ""]
    if days:
        lines.append(
            f"Période : {days[0].isoformat()} → {days[-1].isoformat()} ({len(days)} jours)"
        )
    lines += ["", "## Résultats (nets de tous les coûts)", "", metrics_table(m), ""]
    lines += ["## Benchmarks (mêmes coûts)", "", bench_table(bench), ""]
    lines += ["## Verdict", "", *[f"* {v}" for v in verdict(m, bench)], ""]
    if skipped:
        lines += ["## Jours ignorés", ""]
        lines += [f"* {d} : {r}" for d, r in sorted(skipped.items())]
        lines.append("")
    lines += ["## Biais et limites à garder en tête", "", *[f"* {b}" for b in BIASES], ""]
    return "\n".join(lines)


def walkforward_report(wf: WalkForwardResult, bench: Sequence[BenchResult], data_note: str) -> str:
    lines = ["# Walk-forward", "", f"> {data_note}", ""]
    if wf.oos_metrics is None:
        lines += [f"**{wf.message}**", ""]
        return "\n".join(lines)
    lines += [
        f"{len(wf.windows)} fenêtres, {wf.grid_size} combinaisons de paramètres testées par fenêtre, "
        f"{wf.n_days} jours de données. Seuls les résultats HORS ÉCHANTILLON (test) comptent.",
        "",
        "| Entraînement | Test | Paramètres retenus | Score entr. | P&L test | Trades test |",
        "|---|---|---|---|---|---|",
    ]
    for w in wf.windows:
        lines.append(
            f"| {w.train[0]}→{w.train[-1]} | {w.test[0]}→{w.test[-1]} | {w.best_params} "
            f"| {_f(w.train_score, 2, ' €')} | {_f(w.test_metrics.net_pnl, 2, ' €')} "
            f"| {w.test_metrics.n_trades} |"
        )
    lines += ["", "## Agrégat hors échantillon", "", metrics_table(wf.oos_metrics), ""]
    lines += ["## Benchmarks sur les jours de test", "", bench_table(bench), ""]
    lines += ["## Verdict", "", *[f"* {v}" for v in verdict(wf.oos_metrics, bench)], ""]
    lines += [
        f"* Avec {wf.grid_size} combinaisons testées, le meilleur score d'entraînement est "
        "mécaniquement optimiste : comparez-le au P&L de test.",
        "",
        "## Biais et limites",
        "",
        *[f"* {b}" for b in BIASES],
        "",
    ]
    return "\n".join(lines)


def sensitivity_report(rows: Sequence[SensitivityRow], data_note: str) -> str:
    lines = [
        "# Sensibilité aux frais et au spread",
        "",
        f"> {data_note}",
        "",
        "Multiplicateur appliqué au barème de courtage ; spread supposé en points de base "
        f"(slippage fixe {rows[0].slippage_bps if rows else 0} bps).",
        "",
        "| Frais × | Spread (bps) | P&L net | Trades | Profit factor | Coûts totaux |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r.fee_multiplier:g} | {r.spread_bps:g} | {_f(r.net_pnl, 2, ' €')} | {r.n_trades} "
            f"| {_f(r.profit_factor, 2)} | {_f(r.total_costs, 2, ' €')} |"
        )
    zero = [r for r in rows if r.fee_multiplier == 0 and r.spread_bps == 0]
    lines.append("")
    if zero and zero[0].net_pnl <= 0:
        lines.append(
            "* **Même sans frais ni spread, la stratégie perd de l'argent sur cet échantillon** : "
            "il n'y a pas d'avantage brut à protéger."
        )
    elif zero:
        lines.append(
            "* Comparez la ligne « 0 frais / 0 spread » à la ligne réaliste : l'écart montre "
            "combien de l'avantage brut est mangé par les coûts."
        )
    lines.append(
        "* Les trades refusés pour spread > seuil (risk.max_spread_bps) n'apparaissent pas."
    )
    return "\n".join(lines) + "\n"
