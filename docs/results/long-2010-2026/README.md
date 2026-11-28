# Résultats sur 16 ans (novembre 2010 → novembre 2026) — proxy HistData 1 min

Données : proxy EUR des ETF (`indice USD / EURUSD`, HistData 1 min), 3 800 à 3 900 séances
tradables. Fidélité vérifiée sur les 10 séances communes avec les vraies barres Yahoo :
corrélation du mouvement 15h25 → 15h45 de **0,9986** (PUST) et **0,9989** (PSP5), écart-type de
l'écart 5,5 pb et 2,9 pb, bêta 0,97. Barème « utilisateur » : achat 0,30 %, vente 1,99 € jusqu'à
500 € puis 0,50 % (≈ 89 pb l'aller-retour, spread et slippage compris).

## 1. L'ouverture US monte-t-elle ? (étude statistique, achat 15h25)

| Horizon de revente | PUST : P(hausse) / moyenne | PSP5 : P(hausse) / moyenne |
|---|---|---|
| ouverture + 5 min | 50,2 % / +0,07 pb (t = 0,20) | 50,7 % / +0,19 pb (t = 0,68) |
| ouverture + 30 min | 51,1 % / −0,06 pb (t = −0,11) | 50,7 % / +0,03 pb (t = 0,08) |
| ouverture + 115 min | 52,0 % / +0,58 pb (t = 0,56) | 52,7 % / +0,33 pb (t = 0,42) |

**Non : sans condition, c'est pile ou face, avec une moyenne nulle.** Détail par indicateur :
[`open_effect_PUST.md`](open_effect_PUST.md), [`open_effect_PSP5.md`](open_effect_PSP5.md).

Seul signal conditionnel notable : après une **forte hausse dans l'heure précédant 15h25**
(+15 pb ou plus), la suite est baissière (−4 pb à +30 min, t ≈ −2,5). C'est l'idée « si ça va baisser,
on vend », mais elle vaut ~4 pb contre ~89 pb de frais.

## 2. Règles d'analyste choisies sur le passé, testées hors échantillon (walk-forward)

| Variante (PUST) | Sans coût | Spread + slippage seuls (9 pb) | Barème utilisateur (89 pb) |
|---|---|---|---|
| Achat avant l'ouverture (775 trades) | +3,0 pb/trade (t = 1,15) | −6,0 pb (t = −2,3) | −86 pb (t = −33) |
| Allègement : vendre avant, racheter après (642 trades) | −1,3 pb (t = −0,6) | −10,3 pb | −90 pb |

## 3. Backtests du moteur complet (risque, frais exacts, exécution à la barre suivante)

| Stratégie (PUST, 10 000 €) | Coûts | Trades | Moyenne / trade | Résultat |
|---|---|---|---|---|
| Achat 15h25 → vente 16h00 | aucun | 3 853 | +0,29 pb (t = 0,52) | +5,1 % en 16 ans |
| Achat 15h25 → vente 16h00 | spread 5 pb + slippage 2 pb | 3 853 | −8,7 pb | −81 % |
| Achat 15h25 → vente 16h00 | barème utilisateur | 1 405 (compte ruiné) | — | **−99,7 %** ([détail](open_drift_PUST.md)) |
| ORB (cassure 15 min) | aucun | 2 666 | +0,07 pb (t = 0,10) | +0,6 % |
| ORB (cassure 15 min) | spread 5 pb + slippage 2 pb | 2 666 | −8,7 pb | −68 % |
| ORB (cassure 15 min) | barème utilisateur | 1 492 (compte ruiné) | — | **−99,4 %** ([détail](orb_PUST.md)) |
| Buy & hold PUST (référence) | barème utilisateur | 1 | — | **+1 473 %** |

## Conclusion

1. Il n'existe **pas d'effet d'ouverture exploitable** sur ces ETF : même sans aucun frais, plusieurs
   milliers de trades donnent un gain statistiquement nul.
2. Avec un aller-retour à ~0,8–0,9 %, toute stratégie intraday perd mécaniquement environ 0,9 % par
   trade ; un trade par jour détruit le capital en 1 à 2 ans.
3. Inverser le sens (vendre avant, racheter après) ne change rien : l'avantage brut est nul dans les
   deux sens et les frais sont payés deux fois.
4. Ce qui a rapporté sur la période, c'est la détention longue (+1 473 %), dont les coûts ne sont
   payés qu'une fois. Le résultat passé ne garantit rien pour l'avenir.
