# Effet d'ouverture US — PSP5.PA

> PROXY reconstruit (HistData 1 min : indice USD / EURUSD, 1022662 barres) — pas le prix réel de l'ETF à Paris. Fidélité mesurée sur le mouvement 15h25→15h45 : voir `peabot proxy-validate`.

Séances : 3840 (2010-11-15 → 2026-11-13). Décision à l'ouverture US -5 min (15h25 en temps normal) ; rendements exprimés en points de base (1 pb = 0,01 %).

## 1. Est-ce que ça monte à l'ouverture ? (sans condition)

| Achat à la décision, revente à | Séances | P(hausse) | Moyenne | Médiane | Écart-type | t |
|---|---|---|---|---|---|---|
| ouverture + 5 min | 3840 | 50.7% | +0.19 | +0.18 | 17 | +0.68 |
| ouverture + 15 min | 3840 | 50.6% | -0.26 | +0.19 | 23 | -0.71 |
| ouverture + 30 min | 3840 | 50.7% | +0.03 | +0.30 | 27 | +0.08 |
| ouverture + 60 min | 3840 | 51.7% | +0.28 | +0.99 | 34 | +0.51 |
| ouverture + 115 min | 3840 | 52.7% | +0.33 | +2.49 | 49 | +0.42 |

Un |t| < 2 signifie que la moyenne n'est pas distinguable de zéro.

## 2. Selon les indicateurs connus avant la décision

### Cible : ouverture + 5 min

**Gap depuis la clôture précédente (pb)** (corrélation -0.058)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -825.1 | -49.0 | 768 | +0.93 | 54.0% | +1.24 |
| 1 | -48.9 | -7.5 | 768 | +0.73 | 51.3% | +1.45 |
| 2 | -7.4 | 23.6 | 767 | +0.29 | 48.5% | +0.51 |
| 3 | 23.6 | 61.0 | 768 | -0.61 | 50.8% | -1.29 |
| 4 | 61.0 | 612.8 | 768 | -0.43 | 49.0% | -0.60 |

**Mouvement dans l'heure précédant la décision (pb)** (corrélation -0.036)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -260.4 | -12.5 | 768 | +0.70 | 50.9% | +1.13 |
| 1 | -12.5 | -3.4 | 767 | +0.08 | 52.5% | +0.15 |
| 2 | -3.4 | 4.1 | 768 | +1.18 | 51.2% | +2.11 |
| 3 | 4.1 | 12.7 | 767 | +0.58 | 51.2% | +1.31 |
| 4 | 12.7 | 295.6 | 768 | -1.62 | 47.8% | -1.97 |

**VIX de la veille** (corrélation +0.037)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 9.1 | 13.3 | 773 | -0.30 | 49.5% | -0.74 |
| 1 | 13.3 | 15.4 | 765 | +0.37 | 49.4% | +0.73 |
| 2 | 15.4 | 17.7 | 767 | +0.01 | 52.3% | +0.01 |
| 3 | 17.7 | 21.8 | 769 | +0.71 | 52.7% | +1.33 |
| 4 | 21.8 | 82.7 | 766 | +0.15 | 49.7% | +0.16 |

**Rendement de la veille 15h25 → 17h25 (pb)** (corrélation +0.008)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -335.9 | -31.6 | 768 | -0.07 | 51.2% | -0.09 |
| 1 | -31.6 | -7.8 | 768 | +0.25 | 50.3% | +0.46 |
| 2 | -7.8 | 10.8 | 767 | -0.21 | 50.5% | -0.40 |
| 3 | 10.8 | 33.3 | 768 | -0.02 | 50.5% | -0.03 |
| 4 | 33.3 | 308.7 | 768 | +0.96 | 51.2% | +1.38 |

**Jour de la semaine (0 = lundi)** (corrélation +0.004)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 0.0 | 0.0 | 708 | +0.08 | 51.3% | +0.19 |
| 1 | 1.0 | 1.0 | 798 | +0.33 | 50.6% | +0.70 |
| 2 | 2.0 | 2.0 | 790 | -0.00 | 48.0% | -0.00 |
| 3 | 3.0 | 3.0 | 782 | +0.09 | 50.4% | +0.13 |
| 4 | 4.0 | 4.0 | 762 | +0.43 | 53.5% | +0.49 |

### Cible : ouverture + 30 min

**Gap depuis la clôture précédente (pb)** (corrélation -0.043)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -825.1 | -49.0 | 768 | -0.35 | 50.4% | -0.28 |
| 1 | -48.9 | -7.5 | 768 | +2.30 | 54.2% | +2.78 |
| 2 | -7.4 | 23.6 | 767 | +0.06 | 51.5% | +0.07 |
| 3 | 23.6 | 61.0 | 768 | -0.65 | 49.5% | -0.82 |
| 4 | 61.0 | 612.8 | 768 | -1.21 | 48.0% | -1.09 |

**Mouvement dans l'heure précédant la décision (pb)** (corrélation -0.004)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -260.4 | -12.5 | 768 | -0.50 | 50.8% | -0.45 |
| 1 | -12.5 | -3.4 | 767 | +0.14 | 50.2% | +0.16 |
| 2 | -3.4 | 4.1 | 768 | +1.95 | 51.8% | +2.18 |
| 3 | 4.1 | 12.7 | 767 | +0.73 | 51.1% | +0.97 |
| 4 | 12.7 | 295.6 | 768 | -2.21 | 49.7% | -1.78 |

**VIX de la veille** (corrélation +0.003)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 9.1 | 13.3 | 773 | -1.03 | 47.9% | -1.69 |
| 1 | 13.3 | 15.4 | 765 | +0.78 | 51.8% | +1.04 |
| 2 | 15.4 | 17.7 | 767 | -0.12 | 53.7% | -0.14 |
| 3 | 17.7 | 21.8 | 769 | +1.06 | 52.3% | +1.14 |
| 4 | 21.8 | 82.7 | 766 | -0.51 | 48.0% | -0.33 |

**Rendement de la veille 15h25 → 17h25 (pb)** (corrélation +0.016)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -335.9 | -31.6 | 768 | -0.63 | 51.8% | -0.52 |
| 1 | -31.6 | -7.8 | 768 | +0.32 | 53.3% | +0.37 |
| 2 | -7.8 | 10.8 | 767 | -0.33 | 49.0% | -0.43 |
| 3 | 10.8 | 33.3 | 768 | -0.02 | 49.5% | -0.03 |
| 4 | 33.3 | 308.7 | 768 | +0.82 | 50.0% | +0.68 |

**Jour de la semaine (0 = lundi)** (corrélation -0.000)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 0.0 | 0.0 | 708 | -0.19 | 51.3% | -0.22 |
| 1 | 1.0 | 1.0 | 798 | +0.34 | 51.3% | +0.36 |
| 2 | 2.0 | 2.0 | 790 | +0.02 | 50.1% | +0.03 |
| 3 | 3.0 | 3.0 | 782 | -0.07 | 49.0% | -0.06 |
| 4 | 4.0 | 4.0 | 762 | +0.04 | 52.1% | +0.03 |

Avec ~50 cases testées, 2 ou 3 |t| > 2 apparaissent par simple hasard : seuls des écarts **monotones** (qui croissent régulièrement d'un groupe à l'autre) et **confirmés hors échantillon** (section 3) méritent attention.

## 3. Règles d'analyste apprises sur le passé (walk-forward)

Pour chaque fenêtre : sur 500 séances d'entraînement, choix de la meilleure combinaison (règle × horizon) parmi « toujours » ou un quintile extrême d'un indicateur ; application telle quelle aux 125 séances suivantes. Seuls ces résultats hors échantillon comptent.

| Sens | Coûts aller-retour | Trades hors échantillon | Gain net moyen (pb) | t | Total (pb) |
|---|---|---|---|---|---|
| achat avant l'ouverture | sans aucun coût | 841 | +1.39 | +0.73 | +1170 |
| achat avant l'ouverture | 0 € de courtage, spread + slippage seuls (9 pb) | 841 | -7.61 | -3.99 | -6399 |
| achat avant l'ouverture | barème « utilisateur » complet (89 pb pour ~5000 €) | 841 | -87.59 | -45.88 | -73662 |
| allègement : vendre avant, racheter après | sans aucun coût | 665 | -0.12 | -0.07 | -82 |
| allègement : vendre avant, racheter après | 0 € de courtage, spread + slippage seuls (9 pb) | 665 | -9.12 | -5.14 | -6067 |
| allègement : vendre avant, racheter après | barème « utilisateur » complet (89 pb pour ~5000 €) | 665 | -89.10 | -50.20 | -59254 |

## Verdict

* Sans condition, l'ouverture US ne monte pas plus souvent qu'elle ne baisse : |moyenne| ≤ 0.3 pb quel que soit l'horizon.
* Les meilleurs groupes conditionnels valent quelques pb, à comparer à ~89 pb de coûts aller-retour : il faudrait un avantage **10 à 20 fois plus grand** pour couvrir les frais.
* **Même sans aucun coût**, aucune règle apprise sur le passé ne gagne de façon significative hors échantillon (t < 2).
* **Avec des coûts réalistes, toutes les variantes perdent hors échantillon.**

## Biais et limites

* **Surapprentissage** : les paramètres et la stratégie ont été choisis par un humain qui connaît l'historique récent ; le walk-forward limite mais n'élimine pas ce biais.
* **Survivorship / sélection** : les ETF étudiés ont été choisis aujourd'hui, a posteriori.
* **Données limitées** : yfinance (non officiel) ne fournit que ~30 jours de 1 min (8 jours par requête) ; minutes sans transaction absentes ; pas de carnet d'ordres ; données temps réel retardées (~15 min).
* **Exécution simulée** : spread supposé constant, pas de file d'attente, pas d'impact de marché, pas de rejet du courtier, pas de latence réelle. Le réel sera moins favorable.
* **Période courte** : une poignée de semaines ne couvre pas les régimes de marché (krach, forte volatilité, tendance baissière longue).
* **Frais à vérifier** : les barèmes de la config sont des valeurs par défaut « À VÉRIFIER ».
* **Proxy** : indice CFD / EURUSD, pas le carnet de l'ETF à Paris (voir `peabot proxy-validate`).
