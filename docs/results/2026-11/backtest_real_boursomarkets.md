# Backtest ORB — profil BoursoMarkets (achat partenaire à 0 €, À VÉRIFIER)

> Données réelles enregistrées (data/peabot.sqlite, intervalle 1m, 8947 barres, source yfinance non officielle).

Période : 2026-11-02 → 2026-11-25 (18 jours)

## Résultats (nets de tous les coûts)

| Métrique | Valeur |
|---|---|
| Capital initial | 10 000.00 € |
| Capital final | 9 645.97 € |
| P&L net (tous coûts inclus) | -354.03 € |
| Rendement net | -3.540 % |
| Drawdown max | 3.540 % |
| Profit factor | 0.04 |
| Espérance / trade | -25.29 € |
| Taux de réussite | 7.1 % |
| Nombre de trades | 14 |
| Jours simulés | 18 |
| Frais de courtage cumulés | 272.12 € |
| Coût du spread cumulé | 27.24 € |
| Coût du slippage cumulé | 20.97 € |
| P&L brut avant coûts | -33.70 € |

## Benchmarks (mêmes coûts)

| Benchmark | P&L net | Rendement | Trades | Coûts |
|---|---|---|---|---|
| cash (ne rien faire) | 0.00 € | 0.000 % | 0 | 0.00 € |
| buy & hold (période) | -602.92 € | -6.029 % | 1 | 55.11 € |
| intraday naïf (achat ouverture US, vente heure limite) | -670.70 € | -6.707 % | 18 | 505.87 € |

## Verdict

* **Échantillon trop petit** (14 trades < 30) : les chiffres ci-dessus ne sont PAS statistiquement significatifs.
* **La stratégie ne bat pas ses coûts sur cet échantillon** (P&L net ≤ 0).
* La stratégie fait mieux que le benchmark « buy & hold (période) » (-602.92 €).
* Attention : « buy & hold (période) » est négatif sur la période. Le battre en restant surtout en cash n'est pas un mérite de la stratégie.
* La stratégie fait mieux que le benchmark « intraday naïf (achat ouverture US, vente heure limite) » (-670.70 €).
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
