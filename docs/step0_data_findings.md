# Étape 0 — Vérifications des données (2026-11-28)

Mesures faites avec `yfinance 1.8.0` le samedi 28/11/2026 (dernière séance : vendredi 27/11).
Commande reproductible : `peabot probe` (voir README).

## Tickers

| Ticker Yahoo | Nom renvoyé par Yahoo | Place | Devise | Données |
|---|---|---|---|---|
| `PSP5.PA` | Amundi PEA S&P 500 UCITS ETF Acc | Paris | EUR | OK |
| `PUST.PA` | Amundi PEA Nasdaq-100 UCITS ETF Acc | Paris | EUR | OK |
| `ESE.PA` | BNP Paribas Easy S&P 500 UCITS ETF EUR C | Paris | EUR | OK |

Les trois tickers renvoient des données ; ils sont conservés.
**ISIN non vérifiés** : yfinance récupère l'ISIN via un service tiers non joignable ici.
Les ISIN de la config sont marqués « À VÉRIFIER » (fiche émetteur / Euronext), de même que
l'éligibilité PEA et le statut « partenaire » BoursoBank.

## Profondeur de l'historique (par requête)

| Intervalle | Profondeur obtenue | Remarque |
|---|---|---|
| 1m | ~8 jours calendaires **par requête** (18/11 → 27/11) | erreur explicite au-delà : « Only 8 days worth of 1m » ; en découpant en requêtes de 7 jours on remonte à ~30 jours (02/11 → 27/11 obtenu) |
| 2m | ~40 jours (depuis 19/10) | |
| 5m / 15m | ~60 jours (depuis 07/09) | |
| 1h | ~2 ans (depuis 01/2024) | |
| 1d | depuis 2013/2014 | |

Conséquence : **l'historique 1 min doit être enregistré soi-même** (`peabot record`, qui relit par
défaut les 14 derniers jours) ; au-delà d'environ 30 jours, les barres 1 min sont perdues.

## Qualité des barres 1 min

* Horodatage = début de barre, fuseau Europe/Paris. Première barre vue à 09:04 (pas 09:00), dernière à 17:29.
* **Les minutes sans transaction sont absentes** (pas de barre à volume 0). Dans la fenêtre
  15h15–17h30 (135 min), on observe de 0 à 28 minutes manquantes par jour selon le titre.
  Un « trou » n'est donc pas forcément une panne : le détecteur de trous le signale, la stratégie
  exige une couverture minimale de la plage d'ouverture.
* Volume présent et non nul sur les barres existantes.

## Temps réel

* Yahoo indique `exchangeDataDelayedBy = 15` pour la place de Paris : **données retardées de 15 min**.
  Non mesuré en séance (samedi). À mesurer avec `peabot probe` un jour ouvré.
* `bid`/`ask` renvoyés à 0 : **aucun spread mesurable** via Yahoo. Le spread est donc un paramètre
  (`fees.spread_bps`, À VÉRIFIER sur le carnet d'ordres du courtier).

## Implications

1. Le mode `paper` en direct décide sur des données retardées : c'est une simulation « décalée »,
   pas une exécution réaliste en temps réel.
2. Le mode `manual` affiche des ordres basés sur des prix vieux de ~15 min : toujours vérifier le
   prix réel sur l'écran du courtier et utiliser des ordres à cours limité.
3. Un backtest 1 min n'est possible que sur les jours enregistrés ; les données 5 min (~60 j)
   permettent un backtest plus long mais encore statistiquement très insuffisant.
