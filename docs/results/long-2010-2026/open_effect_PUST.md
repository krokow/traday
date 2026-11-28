# Effet d'ouverture US — PUST.PA

> PROXY reconstruit (HistData 1 min : indice USD / EURUSD, 1100336 barres) — pas le prix réel de l'ETF à Paris. Fidélité mesurée sur le mouvement 15h25→15h45 : voir `peabot proxy-validate`.

Séances : 3847 (2010-11-15 → 2026-11-13). Décision à l'ouverture US -5 min (15h25 en temps normal) ; rendements exprimés en points de base (1 pb = 0,01 %).

## 1. Est-ce que ça monte à l'ouverture ? (sans condition)

| Achat à la décision, revente à | Séances | P(hausse) | Moyenne | Médiane | Écart-type | t |
|---|---|---|---|---|---|---|
| ouverture + 5 min | 3847 | 50.2% | +0.07 | +0.03 | 21 | +0.20 |
| ouverture + 15 min | 3847 | 49.8% | -0.35 | -0.06 | 28 | -0.76 |
| ouverture + 30 min | 3847 | 51.1% | -0.06 | +0.53 | 35 | -0.11 |
| ouverture + 60 min | 3847 | 51.4% | -0.11 | +0.79 | 43 | -0.16 |
| ouverture + 115 min | 3847 | 52.0% | +0.58 | +2.56 | 65 | +0.56 |

Un |t| < 2 signifie que la moyenne n'est pas distinguable de zéro.

## 2. Selon les indicateurs connus avant la décision

### Cible : ouverture + 5 min

**Gap depuis la clôture précédente (pb)** (corrélation -0.055)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -963.7 | -59.2 | 770 | +1.54 | 52.7% | +1.73 |
| 1 | -59.1 | -8.1 | 769 | +0.72 | 50.8% | +1.17 |
| 2 | -8.1 | 30.7 | 769 | -0.70 | 48.2% | -1.02 |
| 3 | 30.8 | 76.5 | 769 | -0.40 | 51.9% | -0.54 |
| 4 | 76.5 | 720.4 | 769 | -0.81 | 47.6% | -1.02 |

**Mouvement dans l'heure précédant la décision (pb)** (corrélation -0.047)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -260.1 | -14.0 | 769 | +0.36 | 50.8% | +0.46 |
| 1 | -14.0 | -3.2 | 769 | +0.58 | 51.2% | +0.91 |
| 2 | -3.2 | 4.6 | 769 | +1.19 | 49.7% | +1.98 |
| 3 | 4.6 | 14.8 | 769 | +0.99 | 52.4% | +1.60 |
| 4 | 14.8 | 252.6 | 769 | -2.75 | 47.1% | -2.71 |

**VIX de la veille** (corrélation +0.022)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 9.1 | 13.3 | 771 | +0.04 | 49.4% | +0.08 |
| 1 | 13.3 | 15.4 | 771 | +0.58 | 51.0% | +1.02 |
| 2 | 15.4 | 17.7 | 768 | -0.74 | 49.6% | -1.18 |
| 3 | 17.7 | 21.8 | 770 | +1.19 | 52.1% | +1.61 |
| 4 | 21.8 | 82.7 | 767 | -0.73 | 49.2% | -0.63 |

**Rendement de la veille 15h25 → 17h25 (pb)** (corrélation +0.023)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -341.4 | -43.7 | 770 | -0.50 | 50.1% | -0.51 |
| 1 | -43.6 | -9.9 | 769 | -0.25 | 48.1% | -0.38 |
| 2 | -9.9 | 15.9 | 769 | -0.47 | 50.5% | -0.80 |
| 3 | 15.9 | 46.5 | 769 | +0.74 | 51.1% | +1.20 |
| 4 | 46.5 | 398.3 | 769 | +0.83 | 51.5% | +1.00 |

**Jour de la semaine (0 = lundi)** (corrélation -0.001)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 0.0 | 0.0 | 711 | +0.14 | 50.9% | +0.23 |
| 1 | 1.0 | 1.0 | 794 | +0.51 | 50.3% | +0.84 |
| 2 | 2.0 | 2.0 | 795 | -0.73 | 47.7% | -1.02 |
| 3 | 3.0 | 3.0 | 780 | +0.25 | 50.8% | +0.31 |
| 4 | 4.0 | 4.0 | 767 | +0.19 | 51.8% | +0.20 |

### Cible : ouverture + 30 min

**Gap depuis la clôture précédente (pb)** (corrélation -0.054)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -963.7 | -59.2 | 770 | +1.41 | 51.9% | +0.94 |
| 1 | -59.1 | -8.1 | 769 | +1.55 | 53.6% | +1.30 |
| 2 | -8.1 | 30.7 | 769 | -0.90 | 50.7% | -0.87 |
| 3 | 30.8 | 76.5 | 769 | -0.73 | 50.8% | -0.61 |
| 4 | 76.5 | 720.4 | 769 | -1.59 | 48.6% | -1.24 |

**Mouvement dans l'heure précédant la décision (pb)** (corrélation -0.041)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -260.1 | -14.0 | 769 | -0.04 | 52.7% | -0.03 |
| 1 | -14.0 | -3.2 | 769 | +0.17 | 50.8% | +0.16 |
| 2 | -3.2 | 4.6 | 769 | +1.52 | 52.3% | +1.41 |
| 3 | 4.6 | 14.8 | 769 | +2.20 | 52.1% | +2.25 |
| 4 | 14.8 | 252.6 | 769 | -4.00 | 47.9% | -2.49 |

**VIX de la veille** (corrélation +0.002)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 9.1 | 13.3 | 771 | -0.50 | 48.1% | -0.64 |
| 1 | 13.3 | 15.4 | 771 | +0.24 | 50.1% | +0.26 |
| 2 | 15.4 | 17.7 | 768 | -0.77 | 51.8% | -0.70 |
| 3 | 17.7 | 21.8 | 770 | +2.40 | 54.5% | +1.85 |
| 4 | 21.8 | 82.7 | 767 | -1.69 | 51.1% | -0.92 |

**Rendement de la veille 15h25 → 17h25 (pb)** (corrélation +0.002)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | -341.4 | -43.7 | 770 | +0.26 | 51.0% | +0.17 |
| 1 | -43.6 | -9.9 | 769 | -1.14 | 51.6% | -1.00 |
| 2 | -9.9 | 15.9 | 769 | -0.01 | 51.6% | -0.01 |
| 3 | 15.9 | 46.5 | 769 | +0.62 | 51.0% | +0.62 |
| 4 | 46.5 | 398.3 | 769 | +0.01 | 50.5% | +0.00 |

**Jour de la semaine (0 = lundi)** (corrélation -0.021)

| Groupe | de | à | Séances | Moyenne (pb) | P(hausse) | t |
|---|---|---|---|---|---|---|
| 0 | 0.0 | 0.0 | 711 | +1.24 | 52.2% | +1.09 |
| 1 | 1.0 | 1.0 | 794 | +1.08 | 52.5% | +0.93 |
| 2 | 2.0 | 2.0 | 795 | -1.53 | 50.2% | -1.36 |
| 3 | 3.0 | 3.0 | 780 | -0.31 | 49.5% | -0.22 |
| 4 | 4.0 | 4.0 | 767 | -0.68 | 51.4% | -0.49 |

Avec ~50 cases testées, 2 ou 3 |t| > 2 apparaissent par simple hasard : seuls des écarts **monotones** (qui croissent régulièrement d'un groupe à l'autre) et **confirmés hors échantillon** (section 3) méritent attention.

## 3. Règles d'analyste apprises sur le passé (walk-forward)

Pour chaque fenêtre : sur 500 séances d'entraînement, choix de la meilleure combinaison (règle × horizon) parmi « toujours » ou un quintile extrême d'un indicateur ; application telle quelle aux 125 séances suivantes. Seuls ces résultats hors échantillon comptent.

| Sens | Coûts aller-retour | Trades hors échantillon | Gain net moyen (pb) | t | Total (pb) |
|---|---|---|---|---|---|
| achat avant l'ouverture | sans aucun coût | 775 | +3.03 | +1.15 | +2345 |
| achat avant l'ouverture | 0 € de courtage, spread + slippage seuls (9 pb) | 775 | -5.97 | -2.27 | -4630 |
| achat avant l'ouverture | barème « utilisateur » complet (89 pb pour ~5000 €) | 775 | -85.95 | -32.62 | -66615 |
| allègement : vendre avant, racheter après | sans aucun coût | 642 | -1.28 | -0.56 | -821 |
| allègement : vendre avant, racheter après | 0 € de courtage, spread + slippage seuls (9 pb) | 642 | -10.28 | -4.49 | -6599 |
| allègement : vendre avant, racheter après | barème « utilisateur » complet (89 pb pour ~5000 €) | 642 | -90.26 | -39.46 | -57947 |

## Verdict

* Sans condition, l'ouverture US ne monte pas plus souvent qu'elle ne baisse : |moyenne| ≤ 0.6 pb quel que soit l'horizon.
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
