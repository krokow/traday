# Backtest opening_range_breakout

> PROXY reconstruit (HistData 1 min : indice USD / EURUSD, 1100336 barres) — pas le prix réel de l'ETF à Paris. Fidélité mesurée sur le mouvement 15h25→15h45 : voir `peabot proxy-validate`.

Période : 2010-11-15 → 2026-11-13 (3929 jours)

## Résultats (nets de tous les coûts)

| Métrique | Valeur |
|---|---|
| Capital initial | 10 000.00 € |
| Capital final | 57.86 € |
| P&L net (tous coûts inclus) | -9 942.14 € |
| Rendement net | -99.421 % |
| Drawdown max | 99.421 % |
| Profit factor | 0.00 |
| Espérance / trade | -6.66 € |
| Taux de réussite | 0.5 % |
| Nombre de trades | 1492 |
| Jours simulés | 3929 |
| Frais de courtage cumulés | 8 919.31 € |
| Coût du spread cumulé | 561.42 € |
| Coût du slippage cumulé | 412.12 € |
| P&L brut avant coûts | -49.29 € |

## Benchmarks (mêmes coûts)

| Benchmark | P&L net | Rendement | Trades | Coûts |
|---|---|---|---|---|
| cash (ne rien faire) | 0.00 € | 0.000 % | 0 | 0.00 € |
| buy & hold (période) | 147 299.81 € | 1 472.998 % | 1 | 895.39 € |
| intraday naïf (achat ouverture US, vente heure limite) | -9 965.99 € | -99.660 % | 3929 | 10 271.51 € |

## Verdict

* **La stratégie ne bat pas ses coûts sur cet échantillon** (P&L net ≤ 0).
* La stratégie fait moins bien que le benchmark « buy & hold (période) » (147 299.81 €).
* La stratégie fait mieux que le benchmark « intraday naïf (achat ouverture US, vente heure limite) » (-9 965.99 €).
* Attention : « intraday naïf (achat ouverture US, vente heure limite) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.

## Jours ignorés

* 2010-11-25 : XNYS fermé
* 2010-11-26 : demi-séance (non confirmée dans la config)
* 2010-12-31 : demi-séance (non confirmée dans la config)
* 2011-01-17 : XNYS fermé
* 2011-02-21 : XNYS fermé
* 2011-04-25 : XPAR fermé
* 2011-05-30 : XNYS fermé
* 2011-07-04 : XNYS fermé
* 2011-09-05 : XNYS fermé
* 2011-11-24 : XNYS fermé
* 2011-11-25 : demi-séance (non confirmée dans la config)
* 2012-01-16 : XNYS fermé
* 2012-02-20 : XNYS fermé
* 2012-04-06 : XPAR fermé
* 2012-04-09 : XPAR fermé
* 2012-05-01 : XPAR fermé
* 2012-05-28 : XNYS fermé
* 2012-07-03 : demi-séance (non confirmée dans la config)
* 2012-07-04 : XNYS fermé
* 2012-09-03 : XNYS fermé
* 2012-10-29 : XNYS fermé
* 2012-10-30 : XNYS fermé
* 2012-11-22 : XNYS fermé
* 2012-11-23 : demi-séance (non confirmée dans la config)
* 2012-12-24 : demi-séance (non confirmée dans la config)
* 2012-12-26 : XPAR fermé
* 2012-12-31 : demi-séance (non confirmée dans la config)
* 2013-01-21 : XNYS fermé
* 2013-02-18 : XNYS fermé
* 2013-04-01 : XPAR fermé
* 2013-05-01 : XPAR fermé
* 2013-05-27 : XNYS fermé
* 2013-07-03 : demi-séance (non confirmée dans la config)
* 2013-07-04 : XNYS fermé
* 2013-09-02 : XNYS fermé
* 2013-11-28 : XNYS fermé
* 2013-11-29 : demi-séance (non confirmée dans la config)
* 2013-12-24 : demi-séance (non confirmée dans la config)
* 2013-12-26 : XPAR fermé
* 2013-12-31 : demi-séance (non confirmée dans la config)
* 2014-01-20 : XNYS fermé
* 2014-02-17 : XNYS fermé
* 2014-04-21 : XPAR fermé
* 2014-05-01 : XPAR fermé
* 2014-05-26 : XNYS fermé
* 2014-07-03 : demi-séance (non confirmée dans la config)
* 2014-07-04 : XNYS fermé
* 2014-09-01 : XNYS fermé
* 2014-11-27 : XNYS fermé
* 2014-11-28 : demi-séance (non confirmée dans la config)
* 2014-12-24 : demi-séance (non confirmée dans la config)
* 2014-12-26 : XPAR fermé
* 2014-12-31 : demi-séance (non confirmée dans la config)
* 2015-01-19 : XNYS fermé
* 2015-02-16 : XNYS fermé
* 2015-04-03 : XPAR fermé
* 2015-04-06 : XPAR fermé
* 2015-05-01 : XPAR fermé
* 2015-05-25 : XNYS fermé
* 2015-07-03 : XNYS fermé
* 2015-09-07 : XNYS fermé
* 2015-11-26 : XNYS fermé
* 2015-11-27 : demi-séance (non confirmée dans la config)
* 2015-12-24 : demi-séance (non confirmée dans la config)
* 2015-12-31 : demi-séance (non confirmée dans la config)
* 2016-01-18 : XNYS fermé
* 2016-02-15 : XNYS fermé
* 2016-03-28 : XPAR fermé
* 2016-05-30 : XNYS fermé
* 2016-07-04 : XNYS fermé
* 2016-09-05 : XNYS fermé
* 2016-11-24 : XNYS fermé
* 2016-11-25 : demi-séance (non confirmée dans la config)
* 2017-01-16 : XNYS fermé
* 2017-04-17 : XPAR fermé
* 2017-05-01 : XPAR fermé
* 2017-05-29 : XNYS fermé
* 2017-07-03 : demi-séance (non confirmée dans la config)
* 2017-07-04 : XNYS fermé
* 2017-09-04 : XNYS fermé
* 2017-11-23 : XNYS fermé
* 2017-11-24 : demi-séance (non confirmée dans la config)
* 2017-12-26 : XPAR fermé
* 2018-01-15 : XNYS fermé
* 2018-02-19 : XNYS fermé
* 2018-04-02 : XPAR fermé
* 2018-05-01 : XPAR fermé
* 2018-05-28 : XNYS fermé
* 2018-07-03 : demi-séance (non confirmée dans la config)
* 2018-07-04 : XNYS fermé
* 2018-09-03 : XNYS fermé
* 2018-11-22 : XNYS fermé
* 2018-11-23 : demi-séance (non confirmée dans la config)
* 2018-12-05 : XNYS fermé
* 2018-12-24 : demi-séance (non confirmée dans la config)
* 2018-12-26 : XPAR fermé
* 2018-12-31 : demi-séance (non confirmée dans la config)
* 2019-01-21 : XNYS fermé
* 2019-02-18 : XNYS fermé
* 2019-04-22 : XPAR fermé
* 2019-05-01 : XPAR fermé
* 2019-05-27 : XNYS fermé
* 2019-07-03 : demi-séance (non confirmée dans la config)
* 2019-07-04 : XNYS fermé
* 2019-09-02 : XNYS fermé
* 2019-11-28 : XNYS fermé
* 2019-11-29 : demi-séance (non confirmée dans la config)
* 2019-12-24 : demi-séance (non confirmée dans la config)
* 2019-12-26 : XPAR fermé
* 2019-12-31 : demi-séance (non confirmée dans la config)
* 2020-01-20 : XNYS fermé
* 2020-02-17 : XNYS fermé
* 2020-04-13 : XPAR fermé
* 2020-05-01 : XPAR fermé
* 2020-05-25 : XNYS fermé
* 2020-07-03 : XNYS fermé
* 2020-09-07 : XNYS fermé
* 2020-11-26 : XNYS fermé
* 2020-11-27 : demi-séance (non confirmée dans la config)
* 2020-12-24 : demi-séance (non confirmée dans la config)
* 2020-12-31 : demi-séance (non confirmée dans la config)
* 2021-01-18 : XNYS fermé
* 2021-02-15 : XNYS fermé
* 2021-04-02 : XPAR fermé
* 2021-04-05 : XPAR fermé
* 2021-07-05 : XNYS fermé
* 2021-09-06 : XNYS fermé
* 2021-11-25 : XNYS fermé
* 2021-11-26 : demi-séance (non confirmée dans la config)
* 2021-12-31 : demi-séance (non confirmée dans la config)
* 2022-01-17 : XNYS fermé
* 2022-02-21 : XNYS fermé
* 2022-04-18 : XPAR fermé
* 2022-05-30 : XNYS fermé
* 2022-06-20 : XNYS fermé
* 2022-07-04 : XNYS fermé
* 2022-09-05 : XNYS fermé
* 2022-11-24 : XNYS fermé
* 2022-11-25 : demi-séance (non confirmée dans la config)
* 2023-01-16 : XNYS fermé
* 2023-02-20 : XNYS fermé
* 2023-02-28 : aucune donnée
* 2023-03-06 : aucune donnée
* 2023-03-15 : aucune donnée
* 2023-04-03 : aucune donnée
* 2023-04-10 : XPAR fermé
* 2023-05-01 : XPAR fermé
* 2023-05-16 : aucune donnée
* 2023-05-22 : aucune donnée
* 2023-05-29 : XNYS fermé
* 2023-06-19 : XNYS fermé
* 2023-07-03 : demi-séance (non confirmée dans la config)
* 2023-07-21 : aucune donnée
* 2023-09-04 : XNYS fermé
* 2023-11-23 : XNYS fermé
* 2023-11-24 : demi-séance (non confirmée dans la config)
* 2023-12-26 : XPAR fermé
* 2024-01-15 : XNYS fermé
* 2024-02-19 : XNYS fermé
* 2024-04-01 : XPAR fermé
* 2024-05-01 : XPAR fermé
* 2024-05-27 : XNYS fermé
* 2024-06-19 : XNYS fermé
* 2024-07-03 : demi-séance (non confirmée dans la config)
* 2024-07-04 : XNYS fermé
* 2024-09-02 : XNYS fermé
* 2024-11-28 : XNYS fermé
* 2024-11-29 : demi-séance (non confirmée dans la config)
* 2024-12-24 : demi-séance (non confirmée dans la config)
* 2024-12-26 : XPAR fermé
* 2024-12-31 : demi-séance (non confirmée dans la config)
* 2025-01-09 : XNYS fermé
* 2025-01-20 : XNYS fermé
* 2025-02-17 : XNYS fermé
* 2025-04-21 : XPAR fermé
* 2025-05-01 : XPAR fermé
* 2025-05-26 : XNYS fermé
* 2025-06-19 : XNYS fermé
* 2025-07-03 : demi-séance (non confirmée dans la config)
* 2025-07-04 : XNYS fermé
* 2025-09-01 : XNYS fermé
* 2025-11-27 : XNYS fermé
* 2025-11-28 : demi-séance (non confirmée dans la config)
* 2025-12-24 : demi-séance (non confirmée dans la config)
* 2025-12-26 : XPAR fermé
* 2025-12-31 : demi-séance (non confirmée dans la config)
* 2026-01-19 : XNYS fermé
* 2026-02-16 : XNYS fermé
* 2026-04-06 : XPAR fermé
* 2026-05-01 : XPAR fermé
* 2026-05-25 : XNYS fermé
* 2026-06-19 : XNYS fermé
* 2026-07-03 : XNYS fermé
* 2026-09-07 : XNYS fermé

## Biais et limites à garder en tête

* **Surapprentissage** : les paramètres et la stratégie ont été choisis par un humain qui connaît l'historique récent ; le walk-forward limite mais n'élimine pas ce biais.
* **Survivorship / sélection** : les ETF étudiés ont été choisis aujourd'hui, a posteriori.
* **Données limitées** : yfinance (non officiel) ne fournit que ~30 jours de 1 min (8 jours par requête) ; minutes sans transaction absentes ; pas de carnet d'ordres ; données temps réel retardées (~15 min).
* **Exécution simulée** : spread supposé constant, pas de file d'attente, pas d'impact de marché, pas de rejet du courtier, pas de latence réelle. Le réel sera moins favorable.
* **Période courte** : une poignée de semaines ne couvre pas les régimes de marché (krach, forte volatilité, tendance baissière longue).
* **Frais à vérifier** : les barèmes de la config sont des valeurs par défaut « À VÉRIFIER ».
