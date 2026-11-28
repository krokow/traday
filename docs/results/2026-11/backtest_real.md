# Backtest opening_range_breakout

> Données réelles enregistrées (data/peabot.sqlite, intervalle 1m, 8947 barres, source yfinance non officielle).

Période : 2026-11-02 → 2026-11-25 (18 jours)

## Résultats (nets de tous les coûts)

| Métrique | Valeur |
|---|---|
| Capital initial | 10 000.00 € |
| Capital final | 9 554.16 € |
| P&L net (tous coûts inclus) | -445.84 € |
| Rendement net | -4.458 % |
| Drawdown max | 4.458 % |
| Profit factor | 0.00 |
| Espérance / trade | -31.85 € |
| Taux de réussite | 0.0 % |
| Nombre de trades | 14 |
| Jours simulés | 18 |
| Frais de courtage cumulés | 388.19 € |
| Coût du spread cumulé | 19.40 € |
| Coût du slippage cumulé | 14.95 € |
| P&L brut avant coûts | -23.30 € |

## Benchmarks (mêmes coûts)

| Benchmark | P&L net | Rendement | Trades | Coûts |
|---|---|---|---|---|
| cash (ne rien faire) | 0.00 € | 0.000 % | 0 | 0.00 € |
| buy & hold (période) | -652.19 € | -6.522 % | 1 | 104.38 € |
| intraday naïf (achat ouverture US, vente heure limite) | -1 078.94 € | -10.789 % | 18 | 918.40 € |

## Verdict

* **Échantillon trop petit** (14 trades < 30) : les chiffres ci-dessus ne sont PAS statistiquement significatifs.
* **La stratégie ne bat pas ses coûts sur cet échantillon** (P&L net ≤ 0).
* La stratégie fait mieux que le benchmark « buy & hold (période) » (-652.19 €).
* Attention : « buy & hold (période) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.
* La stratégie fait mieux que le benchmark « intraday naïf (achat ouverture US, vente heure limite) » (-1 078.94 €).
* Attention : « intraday naïf (achat ouverture US, vente heure limite) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.

## Jours ignorés

* 2026-11-26 : XNYS fermé
* 2026-11-27 : demi-séance (non confirmée dans la config)

## Biais et limites à garder en tête

* **Surapprentissage** : les paramètres et la stratégie ont été choisis par un humain qui connaît l'historique récent ; le walk-forward limite mais n'élimine pas ce biais.
* **Survivorship / sélection** : les ETF étudiés ont été choisis aujourd'hui, a posteriori.
* **Données limitées** : yfinance (non officiel) ne fournit que ~30 jours de 1 min (8 jours par requête) ; minutes sans transaction absentes ; pas de carnet d'ordres ; données temps réel retardées (~15 min).
* **Exécution simulée** : spread supposé constant, pas de file d'attente, pas d'impact de marché, pas de rejet du courtier, pas de latence réelle. Le réel sera moins favorable.
* **Période courte** : une poignée de semaines ne couvre pas les régimes de marché (krach, forte volatilité, tendance baissière longue).
* **Frais à vérifier** : les barèmes de la config sont des valeurs par défaut « À VÉRIFIER ».

## Trades

| Entrée | Sortie | Qté | Prix entrée | Prix sortie | Frais | P&L net | Motif |
|---|---|---|---|---|---|---|---|
| 2026-11-02 16:12 | 17:25 | 56 | 59.8969 | 59.8531 | 33.52 | -35.98 | sortie forcée (heure limite) |
| 2026-11-03 16:18 | 17:25 | 60 | 59.5568 | 59.5132 | 35.71 | -38.33 | sortie forcée (heure limite) |
| 2026-11-04 15:47 | 17:25 | 43 | 60.2271 | 60.0630 | 25.85 | -32.91 | sortie forcée (heure limite) |
| 2026-11-06 15:46 | 17:25 | 46 | 58.5864 | 58.5336 | 26.93 | -29.35 | sortie forcée (heure limite) |
| 2026-11-09 15:51 | 17:25 | 42 | 58.9365 | 59.0334 | 24.76 | -20.69 | sortie forcée (heure limite) |
| 2026-11-10 15:57 | 17:25 | 56 | 59.1666 | 59.1334 | 33.11 | -34.97 | sortie forcée (heure limite) |
| 2026-11-11 17:00 | 17:25 | 56 | 60.3371 | 60.3128 | 33.77 | -35.13 | sortie forcée (heure limite) |
| 2026-11-12 15:47 | 17:20 | 48 | 60.3171 | 60.8348 | 29.07 | -4.22 | objectif |
| 2026-11-18 16:00 | 16:40 | 39 | 59.0466 | 58.6619 | 22.94 | -37.95 | stop |
| 2026-11-19 15:51 | 16:15 | 48 | 59.3367 | 58.9235 | 28.38 | -48.21 | stop |
| 2026-11-20 15:47 | 16:20 | 56 | 57.3858 | 57.0943 | 32.04 | -48.36 | stop |
| 2026-11-23 16:16 | 17:25 | 31 | 58.4863 | 58.6736 | 18.15 | -12.35 | sortie forcée (heure limite) |
| 2026-11-24 15:47 | 17:25 | 40 | 57.7960 | 57.5441 | 23.05 | -33.13 | sortie forcée (heure limite) |
| 2026-11-25 15:59 | 17:25 | 37 | 56.7155 | 56.3546 | 20.91 | -34.26 | sortie forcée (heure limite) |
