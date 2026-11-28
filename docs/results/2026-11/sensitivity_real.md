# Sensibilité aux frais et au spread

> Données réelles enregistrées (data/peabot.sqlite, intervalle 1m, 8947 barres, source yfinance non officielle).

Multiplicateur appliqué au barème de courtage ; spread supposé en points de base (slippage fixe 2.0 bps).

| Frais × | Spread (bps) | P&L net | Trades | Profit factor | Coûts totaux |
|---|---|---|---|---|---|
| 0 | 0 | -79.26 € | 14 | 0.45 | 25.63 € |
| 0 | 2 | -90.25 € | 14 | 0.41 | 38.76 € |
| 0 | 5 | -105.26 € | 14 | 0.36 | 58.21 € |
| 0 | 10 | -135.71 € | 14 | 0.28 | 90.76 € |
| 0 | 20 | -191.99 € | 14 | 0.17 | 150.65 € |
| 0.5 | 0 | -373.08 € | 14 | 0.02 | 337.77 € |
| 0.5 | 2 | -376.95 € | 14 | 0.02 | 343.26 € |
| 0.5 | 5 | -382.13 € | 14 | 0.02 | 351.63 € |
| 0.5 | 10 | -394.24 € | 14 | 0.02 | 364.35 € |
| 0.5 | 20 | -411.38 € | 14 | 0.01 | 383.76 € |
| 1 | 0 | -440.69 € | 14 | 0.00 | 414.17 € |
| 1 | 2 | -444.04 € | 14 | 0.00 | 417.74 € |
| 1 | 5 | -445.84 € | 14 | 0.00 | 422.54 € |
| 1 | 10 | -451.50 € | 14 | 0.00 | 428.43 € |
| 1 | 20 | -464.53 € | 14 | 0.00 | 442.58 € |
| 2 | 0 | -440.69 € | 14 | 0.00 | 414.17 € |
| 2 | 2 | -444.04 € | 14 | 0.00 | 417.74 € |
| 2 | 5 | -445.84 € | 14 | 0.00 | 422.54 € |
| 2 | 10 | -451.50 € | 14 | 0.00 | 428.43 € |
| 2 | 20 | -464.53 € | 14 | 0.00 | 442.58 € |

* **Même sans frais ni spread, la stratégie perd de l'argent sur cet échantillon** : il n'y a pas d'avantage brut à protéger.
* Les trades refusés pour spread > seuil (risk.max_spread_bps) n'apparaissent pas.
