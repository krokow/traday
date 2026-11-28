# Walk-forward

> Données réelles enregistrées (data/peabot.sqlite, intervalle 1m, 8947 barres, source yfinance non officielle).

2 fenêtres, 9 combinaisons de paramètres testées par fenêtre, 18 jours de données. Seuls les résultats HORS ÉCHANTILLON (test) comptent.

| Entraînement | Test | Paramètres retenus | Score entr. | P&L test | Trades test |
|---|---|---|---|---|---|
| 2026-11-02→2026-11-13 | 2026-11-16→2026-11-19 | {'range_minutes': 30, 'target_r': 1.0} | -211.36 € | 0.00 € | 0 |
| 2026-11-06→2026-11-19 | 2026-11-20→2026-11-25 | {'range_minutes': 30, 'target_r': 1.0} | -103.61 € | -129.64 € | 4 |

## Agrégat hors échantillon

| Métrique | Valeur |
|---|---|
| Capital initial | 10 000.00 € |
| Capital final | 9 870.36 € |
| P&L net (tous coûts inclus) | -129.64 € |
| Rendement net | -1.296 % |
| Drawdown max | 1.296 % |
| Profit factor | 0.00 |
| Espérance / trade | -32.41 € |
| Taux de réussite | 0.0 % |
| Nombre de trades | 4 |
| Jours simulés | 8 |
| Frais de courtage cumulés | 86.80 € |
| Coût du spread cumulé | 4.35 € |
| Coût du slippage cumulé | 3.48 € |
| P&L brut avant coûts | -35.01 € |

## Benchmarks sur les jours de test

| Benchmark | P&L net | Rendement | Trades | Coûts |
|---|---|---|---|---|
| cash (ne rien faire) | 0.00 € | 0.000 % | 0 | 0.00 € |
| buy & hold (période) | -710.88 € | -7.109 % | 1 | 104.08 € |
| intraday naïf (achat ouverture US, vente heure limite) | -600.85 € | -6.008 % | 8 | 414.68 € |

## Verdict

* **Échantillon trop petit** (4 trades < 30) : les chiffres ci-dessus ne sont PAS statistiquement significatifs.
* **La stratégie ne bat pas ses coûts sur cet échantillon** (P&L net ≤ 0).
* La stratégie fait mieux que le benchmark « buy & hold (période) » (-710.88 €).
* Attention : « buy & hold (période) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.
* La stratégie fait mieux que le benchmark « intraday naïf (achat ouverture US, vente heure limite) » (-600.85 €).
* Attention : « intraday naïf (achat ouverture US, vente heure limite) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.

* Avec 9 combinaisons testées, le meilleur score d'entraînement est mécaniquement optimiste : comparez-le au P&L de test.

## Biais et limites

* **Surapprentissage** : les paramètres et la stratégie ont été choisis par un humain qui connaît l'historique récent ; le walk-forward limite mais n'élimine pas ce biais.
* **Survivorship / sélection** : les ETF étudiés ont été choisis aujourd'hui, a posteriori.
* **Données limitées** : yfinance (non officiel) ne fournit que ~30 jours de 1 min (8 jours par requête) ; minutes sans transaction absentes ; pas de carnet d'ordres ; données temps réel retardées (~15 min).
* **Exécution simulée** : spread supposé constant, pas de file d'attente, pas d'impact de marché, pas de rejet du courtier, pas de latence réelle. Le réel sera moins favorable.
* **Période courte** : une poignée de semaines ne couvre pas les régimes de marché (krach, forte volatilité, tendance baissière longue).
* **Frais à vérifier** : les barèmes de la config sont des valeurs par défaut « À VÉRIFIER ».
