# peabot — bot de trading simulé / semi-automatique pour PEA

Bot Python **100 % gratuit** qui applique une stratégie intraday autour de l'ouverture des marchés
américains (15h30 heure de Paris, 14h30 certaines semaines) sur des **ETF éligibles PEA** cotés à
Paris (réplication S&P 500 / Nasdaq-100).

> ⚠️ **Ce bot n'envoie aucun ordre réel.** Il fonctionne en `dry_run` (défaut), en `paper`
> (exécutions simulées) ou en `manual` (il affiche l'ordre à passer vous-même chez le courtier).
> Les résultats obtenus à ce jour sur données réelles sont **négatifs** (voir
> [Résultats actuels](#résultats-actuels-novembre-2026)). Lisez
> [Ce que ce bot ne garantit pas](#ce-que-ce-bot-ne-garantit-pas).

## Sommaire

1. [Installation](#installation)
2. [Démarrage rapide](#démarrage-rapide)
3. [Commandes](#commandes)
4. [Configuration](#configuration) et valeurs **À VÉRIFIER**
5. [Fenêtre de trading et heure d'été](#fenêtre-de-trading-et-heure-dété)
6. [Règles PEA et moteur de risque](#règles-pea-et-moteur-de-risque)
7. [Données : limites de yfinance](#données--limites-de-yfinance)
8. [Stratégie ORB](#stratégie-opening-range-breakout)
9. [Backtest, walk-forward, sensibilité](#backtest-walk-forward-sensibilité)
10. [Live : paper et manuel](#live--paper-et-manuel)
11. [Planification (cron)](#planification)
12. [Architecture](#architecture)
13. [Résultats actuels](#résultats-actuels-novembre-2026)
14. [Limites connues](#limites-connues)
15. [Checklist avant tout passage en réel](#checklist-avant-tout-passage-en-réel)
16. [Ce que ce bot ne garantit pas](#ce-que-ce-bot-ne-garantit-pas)
17. [Développement](#développement)

## Installation

Python 3.11+ ; Linux, macOS ou Windows (testé sous Linux). Aucune clé API, aucun service payant.

```bash
git clone <ce dépôt> traday
```

```bash
cd traday
```

Avec `uv` :

```bash
uv venv && uv pip install -e ".[dev]"
```

Ou avec `pip` :

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt && pip install -e .
```

Dépendances (toutes open source) : pandas, numpy, yfinance, pandas_market_calendars, pydantic,
PyYAML ; en développement pytest, ruff, mypy. Stockage : `sqlite3` de la bibliothèque standard.

## Démarrage rapide

```bash
peabot probe
```

```bash
peabot record --lookback-days 30
```

```bash
peabot backtest --config config/default.yaml --trades
```

```bash
peabot paper --replay 2026-11-25
```

`probe` vérifie les tickers et le retard des données ; `record` remplit la base SQLite
(`data/peabot.sqlite`) avec tout le 1 min encore disponible ; `backtest` produit un rapport chiffré
frais inclus ; `paper --replay` rejoue une séance enregistrée de bout en bout, en accéléré, avec
exactement le code du mode live. Sans données réelles, ajoutez `--synthetic` (démonstration
uniquement).

## Commandes

| Commande | Rôle |
|---|---|
| `peabot probe` | Étape 0 reproductible : tickers, profondeur 1 min, retard déclaré/observé |
| `peabot record [--lookback-days 14] [--provider yahoo\|synthetic]` | Enregistre les barres 1 min en SQLite (idempotent, reprise sur erreur, rapport de trous). À lancer par cron |
| `peabot data-status` | Jours enregistrés et couverture de la fenêtre par jour |
| `peabot calendar [--start D] [--days N]` | Fenêtres de trading à venir (heure US dérivée de New York) |
| `peabot backtest [--start --end --interval --trades --out f.md --synthetic]` | Backtest barre par barre, coûts inclus, benchmarks, verdict |
| `peabot walkforward [--train-days N --test-days M]` | Validation walk-forward hors échantillon |
| `peabot sensitivity` | Grille frais × spread |
| `peabot run` | Séance du jour selon `mode` de la config (`dry_run` par défaut) |
| `peabot paper [--replay D [--synthetic]]` | Séance en paper trading (live retardé ou rejeu) |
| `peabot manual [--replay D]` | Séance semi-automatique : ordres affichés, à passer à la main |
| `peabot manual-pending` | Ordres manuels en attente de confirmation |
| `peabot manual-confirm ID --qty N --price P --fees F` / `--not-filled` | Déclare l'exécution réelle d'un ordre manuel |
| `peabot kill` / `peabot unkill` | Active / désactive le kill switch (fichier `KILL`) |
| `peabot report [--day D] [--mode paper]` | Rapport quotidien depuis le journal |
| `peabot schedule [--mode paper]` | Boucle permanente : séance chaque jour ouvré + enregistrement après clôture |
| `peabot histdata-download` | Historique 1 min gratuit HistData (S&P 500, Nasdaq-100, EUR/USD, 2010 →) + VIX journalier |
| `peabot proxy-build` / `peabot proxy-validate` | Construit le proxy EUR des ETF (`data/proxy.sqlite`) / le compare aux vraies barres |
| `peabot open-effect [--config config/open_drift.yaml]` | Étude statistique de l'effet d'ouverture US (indicateurs, walk-forward, coûts) |
| `... backtest / walkforward / sensitivity --proxy` | Mêmes commandes sur le proxy long (16 ans) |
| `peabot daily-download` / `peabot daily-study` | Historiques journaliers longs / étude des stratégies à faible fréquence |
| `peabot daily-signal [--symbol PUST.PA]` | État du filtre momentum 12 mois et de la moyenne 200 jours (information seulement) |

Options globales (avant ou après la sous-commande) : `--config`, `--log-level`, `--no-log-file`.
Logs : console lisible + `logs/peabot.jsonl` (JSON lines).

## Configuration

Tout est dans [`config/default.yaml`](config/default.yaml), validé par pydantic
(`src/peabot/config.py`) : une clé inconnue ou une valeur incohérente fait échouer le chargement.
Copiez le fichier pour vos essais (`--config ma_config.yaml`).

Sections : `mode`, `calendar`, `window`, `data`, `instruments`, `fees`, `risk`, `strategy`,
`backtest`, `walkforward`, `paths`.

### Valeurs À VÉRIFIER (non inventées : à confirmer par vous)

| Paramètre | Valeur par défaut | Où vérifier |
|---|---|---|
| `fees.profiles.utilisateur` (profil par défaut) : achat 0,30 % ; vente 1,99 € jusqu'à 500 € puis 0,50 % | **communiqué par l'utilisateur** (PUST, 28/11/2026) | Avis d'opéré BoursoBank |
| `fees.profiles.decouverte` : 1,99 € minimum + 0,60 % | **À VÉRIFIER** | Brochure tarifaire BoursoBank |
| `fees.profiles.boursomarkets` : achat partenaire 0 €, vente au barème | **À VÉRIFIER** (conditions, montant minimum `partner_min_order_amount`) | Brochure tarifaire / offre BoursoMarkets |
| `fees.pea_legal_cap_pct` : 0,5 % | **À VÉRIFIER** | Réglementation des frais PEA (ordres en ligne) |
| `fees.spread_bps` : 5 bps, `slippage_bps` : 2 bps | **À VÉRIFIER** / mesurer | Carnet d'ordres du courtier pendant 15h30–17h30 |
| ISIN `FR0011871128` (PSP5), `FR0011871110` (PUST), `FR0011550185` (ESE) | **À VÉRIFIER** | Fiches émetteur (Amundi, BNP Paribas AM) / Euronext |
| `pea_eligible`, `boursomarkets_partner` de chaque instrument | **À VÉRIFIER** | Fiche produit, liste partenaires BoursoBank |

Modèle de courtage : forfait `flat_fee` si le montant est inférieur ou égal à `flat_up_to`, sinon
`frais = max(minimum, fixe + % × montant)` ; le tout **plafonné** à
`pea_legal_cap_pct × montant`. Exemple : un ordre de 99 € au tarif « 1,99 € minimum » paie 0,49 €.
Avec le barème utilisateur, **un aller-retour coûte environ 0,8 % du montant** (0,30 % + 0,50 %),
plus ~0,09 % de spread et de slippage. C'est ce qui condamne l'intraday (voir résultats).

Secrets : aucun n'est nécessaire. Un futur broker lirait les siens **uniquement** via variables
d'environnement (`.env`, ignoré par git, modèle dans `.env.example`).

## Fenêtre de trading et heure d'été

Par défaut (tout est configurable dans `window`) :

* démarrage d'activité : ouverture US − 15 min (15h15) ;
* entrées autorisées : de l'ouverture US jusqu'à **17h20** ;
* **sortie forcée à 17h25** au plus tard (Euronext ferme à 17h30 avec une phase d'enchères) ;
  bornée de toute façon à `clôture Euronext − exchange_close_buffer_minutes`.

L'ouverture US est calculée comme « 9h30 à `America/New_York` » convertie en `Europe/Paris` —
jamais codée en dur. Les semaines où les États-Unis ont changé d'heure et pas l'Europe (mi-mars,
fin octobre/début novembre), l'ouverture tombe à **14h30** et toute la fenêtre d'activité recule
d'une heure (testé dans `tests/test_calendar.py`).

Jours non tradés (calendriers `pandas_market_calendars` `XPAR` et `XNYS`) : fermeture d'Euronext
**ou** du NYSE (ex. Thanksgiving), et **demi-séances** (24/12, 31/12, lendemain de Thanksgiving…)
sauf `calendar.allow_half_days: true`. Si l'ouverture US tombe après la clôture d'Euronext, le jour
est ignoré même si autorisé. `peabot calendar` affiche les fenêtres à venir.

## Règles PEA et moteur de risque

Contraintes dures, appliquées **à deux niveaux** (le `RiskEngine` **et** chaque broker via
`pea_hard_check`) et prouvées par des tests (`tests/test_brokers.py`, `tests/test_risk.py`, dont un
test de 2 000 ordres aléatoires) :

* long uniquement : toute vente supérieure à la quantité détenue est refusée (pas de short) ;
* pas de levier ni de découvert : un achat dont montant + frais dépasse le cash est refusé ;
  invariant `cash >= 0` vérifié après chaque exécution ;
* uniquement les instruments `pea_eligible: true` de la config (whitelist) ; les symboles de la
  stratégie doivent y figurer, sinon la config est rejetée au chargement ;
* quantités entières strictement positives ;
* pas de position la nuit (`risk.allow_overnight: false`).

Le `RiskEngine` valide **chaque entrée** avant exécution : fenêtre horaire, taille max
(`max_position_pct`), risque max par trade frais inclus (`max_risk_per_trade_pct`, stop
obligatoire), cash avec marge, nombre max de trades/jour, une seule position à la fois, spread
> `max_spread_bps`, données périmées (au-delà du retard attendu de la source) ou incohérentes
(horodatage futur, prix hors barre, saut anormal). Les **sorties** ne sont jamais bloquées par ces
règles : elles réduisent le risque.

* **Perte journalière max** (`max_daily_loss_pct`, réalisée + latente) : sortie de position et
  blocage jusqu'au lendemain.
* **Kill switch** : `peabot kill` (ou créer le fichier `KILL`) → plus aucune entrée, positions
  soldées au tour suivant. `peabot unkill` pour réactiver.
* **Sortie forcée** à l'heure limite, même pendant une coupure de données (au dernier prix connu).
* **Modes** : `dry_run` par défaut (rien n'est exécuté, décisions journalisées) ; il faut
  explicitement `peabot paper` ou `mode: paper` ; le mode `manual` est séparé.

## Données : limites de yfinance

Constats détaillés et datés : [`docs/step0_data_findings.md`](docs/step0_data_findings.md).

* yfinance est **non officiel** et peut casser à tout moment ; la source est isolée derrière
  `DataProvider` (`src/peabot/data/provider.py`) pour être remplacée.
* Tickers vérifiés : `PSP5.PA`, `PUST.PA`, `ESE.PA` renvoient des données.
* 1 min : 8 jours **par requête**, environ **30 jours** d'historique au total (requêtes découpées
  automatiquement). Au-delà, les données sont perdues → **lancez `peabot record` tous les jours**.
* Cotations de Paris **retardées d'environ 15 min** (`exchangeDataDelayedBy=15`), à confirmer en
  séance avec `peabot probe`.
* Pas de bid/ask (renvoyés à 0) : le spread est un **paramètre**, pas une mesure.
* **Historique long (proxy)** : pour dépasser ces 30 jours, `peabot histdata-download` récupère le
  1 min gratuit de HistData.com depuis 2010 (S&P 500, Nasdaq-100, EUR/USD), et `peabot proxy-build`
  reconstruit un prix EUR des ETF (`indice / EURUSD`, mis à l'échelle). Fuseau HistData (UTC−5 fixe)
  vérifié : le pic de volatilité tombe à 9h30 New York, été comme hiver. Ce n'est **pas** le prix réel
  de l'ETF à Paris, mais sur les séances communes le mouvement 15h25 → 15h45 a une corrélation de
  0,999 avec l'ETF réel (`peabot proxy-validate`). Dukascopy, essayé d'abord, limite trop fort le
  débit (HTTP 429) pour être utilisable.
* Les minutes sans transaction n'ont pas de barre : 0 à 28 minutes manquantes par jour observées
  dans la fenêtre. L'enregistreur les signale (couverture par jour) ; la stratégie exige une
  couverture minimale de la plage d'ouverture.

## Stratégie Opening Range Breakout

`src/peabot/strategy/opening_range_breakout.py`, derrière l'interface `Strategy`
(`strategy/base.py`, fabrique dans `strategy/registry.py`) :

1. plage haut/bas des `range_minutes` (15) premières minutes après l'ouverture US ;
2. filtres : largeur de plage entre `min_range_bps` et `max_range_bps` (volatilité),
   couverture des barres, volume optionnel (`volume_mult`) ; le spread max est vérifié par le risque ;
3. entrée longue quand une barre **clôture** au-dessus du haut de plage + `breakout_buffer_bps` ;
4. stop sous le bas de plage (`range_low`) ou à `stop_pct` ; objectif à `target_r` × risque ;
5. une seule position, `max_entries_per_day` entrées par jour, sortie forcée avant la clôture.

Aucune promesse de rentabilité. Pour ajouter une stratégie : implémenter `start_day` / `on_bar`
renvoyant des `Signal`, l'enregistrer dans `registry.py`. Rien d'autre ne change.

### Stratégie « open drift » (achat avant l'ouverture US)

`src/peabot/strategy/open_drift.py`, config [`config/open_drift.yaml`](config/open_drift.yaml), qui
hérite de `default.yaml` via `extends:`. Décision à l'ouverture US − 5 min (15h25), exécution à la
barre suivante, sortie temporelle à l'ouverture + `hold_minutes`, stop de sécurité. Filtres
facultatifs connus avant la décision : gap depuis la clôture précédente (qui intègre la nuit et le
pré-marché, donc les news), mouvement de la dernière heure, VIX de la veille, jour de la semaine.
Le scénario « vendre avant une baisse et racheter plus bas » suppose une position détenue la nuit
(long uniquement, pas de vente à découvert) : il est évalué par `peabot open-effect` (section 3).

## Backtest, walk-forward, sensibilité

* **Moteur événementiel** (`backtest/engine.py`) : il utilise le **même** `TradingSession`,
  `RiskEngine` et `PaperBroker` que le live. Un signal calculé à la clôture de la barre *t* est
  exécuté à l'**ouverture de *t+1*** (avec redimensionnement à ce prix si nécessaire). Stops
  intrabarre exécutés au pire de (ouverture, stop) ; objectif jamais testé sur la barre d'entrée.
* **Absence de look-ahead prouvée** (`tests/test_backtest.py`) : perturber toutes les barres après
  un instant T ne change aucune décision ni exécution antérieure à T.
* **Métriques nettes** : rendement, drawdown max, profit factor, espérance par trade, taux de
  réussite, nombre de trades, frais / spread / slippage cumulés, P&L brut avant coûts.
* **Benchmarks** avec les mêmes coûts : ne rien faire, buy & hold de la période, intraday naïf
  (achat à l'ouverture US, vente à l'heure limite).
* **Walk-forward** : fenêtres glissantes ; la meilleure combinaison de la grille
  (`walkforward.grid`) sur l'entraînement est évaluée sur le test suivant ; seuls les résultats
  hors échantillon sont agrégés.
* **Sensibilité** : multiplicateur de frais (0 ; 0,5 ; 1 ; 2) × spread (0 à 20 bps).
* Le rapport émet un **verdict explicite** : « ne bat pas ses coûts », échantillon trop petit
  (< 30 trades), benchmarks négatifs, liste des biais.

## Live : paper et manuel

`live/runner.py` : attend le début d'activité, interroge la source toutes les `poll_seconds`, ne
transmet que les barres terminées, journalise chaque décision (SQLite `state/<mode>/journal.sqlite`)
et écrit un rapport Markdown dans `reports/`.

* **Coupures de données** : erreurs journalisées (`data_error`, `data_outage`), entrées bloquées par
  le contrôle de fraîcheur, rattrapage des barres au retour sans entrée sur données périmées.
* **Reprise propre** : état de séance (`state/<mode>/session_<mode>.json`) et du broker sauvegardés à
  chaque tour ; un redémarrage le même jour restaure la position, le stop, le nombre d'entrées, et
  reconstruit la plage de la stratégie sans réémettre d'ordre.
* **Paper sur données Yahoo** : les décisions sont prises sur des données retardées d'~15 min ; c'est
  une simulation décalée, pas une exécution réaliste en temps réel.
* **Manuel (semi-automatique, recommandé avant tout branchement)** : `ManualBroker` n'exécute rien.
  Il affiche l'instruction complète (sens, quantité, ISIN, ordre à cours limité avec prix,
  validité jour) puis attend `peabot manual-confirm`. Les ordres non confirmés à l'heure limite font
  l'objet d'une instruction d'annulation. **Vérifiez toujours le prix sur l'écran du courtier** :
  les données de référence sont retardées.

## Planification

Option 1 — cron (heure de Paris ; le runner attend lui-même le bon horaire, y compris les semaines à
14h30) :

```bash
crontab -e
```

```text
CRON_TZ=Europe/Paris
5 14 * * 1-5  cd $HOME/traday && .venv/bin/peabot paper  >> logs/cron.log 2>&1
50 17 * * 1-5 cd $HOME/traday && .venv/bin/peabot record >> logs/cron.log 2>&1
```

`CRON_TZ` est reconnu par cronie (Fedora, Arch…) ; sinon, réglez le serveur sur `Europe/Paris`
ou convertissez les heures. Lancer à 14h05 couvre aussi les semaines où l'ouverture US est à 14h30.

Option 2 — processus permanent (par ex. via `systemd` ou `tmux`) :

```bash
peabot schedule --mode paper
```

Le PC ou le petit serveur doit être allumé aux heures de séance. GitHub Actions pourrait exécuter
`peabot record` quotidiennement gratuitement sur un dépôt public, mais il faudrait versionner la base
de données : non mis en place, à évaluer (et ne jamais y publier d'état de compte).

## Architecture

```text
config/default.yaml          fenêtre, instruments, frais, risque, stratégie
src/peabot/
  config.py                  modèles pydantic (validation stricte)
  calendar.py                XPAR/XNYS, ouverture US dérivée de New York, fenêtres
  models.py                  Bar, Order, Position, Fill, Trade, MarketSnapshot
  data/provider.py           interface DataProvider + normalisation
  data/yahoo.py              implémentation yfinance (requêtes découpées)
  data/synthetic.py          données synthétiques déterministes (tests, démo)
  data/store.py              SQLite (barres, journal d'enregistrement)
  data/recorder.py           enregistreur 1 min, reprise, détection de trous
  strategy/                  interface Strategy, ORB, fabrique
  risk/engine.py             RiskEngine (règles dures + limites)
  execution/costs.py         courtage, plafond PEA, spread, slippage
  execution/broker.py        interface Broker + pea_hard_check
  execution/paper.py         PaperBroker (simulation persistante)
  execution/manual.py        ManualBroker (semi-automatique)
  core/session.py            TradingSession : cœur commun backtest / paper / manuel
  backtest/                  moteur, métriques, benchmarks, walk-forward, rapports
  live/                      horloges, rejeu, runner, planificateur, assemblage
  journal.py                 journal SQLite + rapport quotidien
  cli.py                     commandes peabot
docs/                        constats étape 0, guide broker, résultats
tests/                       pytest (calendrier, données, coûts, risque, backtest, live, CLI)
```

## Résultats actuels (novembre 2026)

### Stratégies à faible fréquence (journalières), jusqu'à 76 ans d'historique

Étude complète : [`docs/results/daily-strategies/`](docs/results/daily-strategies/README.md)
(`peabot daily-download` puis `peabot daily-study`). Six règles classiques et publiées
(buy & hold, filtre 200 jours, momentum 12 mois, croisement 50/200, achat sur repli RSI(2),
rotation dual momentum Nasdaq/S&P), pré-enregistrées, testées nettes de tes frais sur les ETF
réels (2014 →), le Nasdaq-100 et le S&P 500 en euros (2003 →) et en dollars (1985 → / 1950 →).

* **0 combinaison sur 38 ne bat le buy & hold en rendement.** Sur les vrais ETF 2014 → 2026 :
  PUST conservé +19,8 %/an ; meilleure alternative (momentum 12 mois) +13,5 %/an.
* Les filtres de tendance **divisent environ par deux la pire chute** (Nasdaq-100 1985 → 2026 :
  −82 % → −46 % avec le momentum 12 mois, pour 14,0 %/an au lieu de 15,1 %).
* Achat sur repli et rotations fréquentes : détruits par les frais.

**Conclusion : la stratégie qui a le mieux marché est d'acheter l'ETF et de le garder**, idéalement
par versements réguliers (frais d'achat payés une fois, aucune taxe en PEA). Pour qui veut une
protection contre les krachs, le **momentum 12 mois vérifié une fois par mois** est le seul filtre
raisonnable (`peabot daily-signal` affiche son état, sans passer d'ordre). Rien ne garantit que le
passé se répète.

### Sur 16 ans (2010 → 2026, proxy HistData 1 min, > 1 000 trades)

Synthèse complète : [`docs/results/long-2010-2026/`](docs/results/long-2010-2026/README.md).

* **L'ouverture US ne monte pas plus souvent qu'elle ne baisse** : achat à 15h25, revente de +5 à
  +115 min, 3 847 séances → 50 à 52 % de hausses, moyenne comprise entre −0,4 et +0,6 pb, jamais
  significative.
* **Achat avant l'ouverture (stratégie `open_drift`)** : 3 853 trades **sans aucun frais**
  → +0,29 pb par trade (t = 0,52), soit zéro. Avec le barème utilisateur (≈ 0,89 % par aller-retour),
  le compte est **ruiné à −99,7 %** après 1 405 trades.
* **ORB** : 2 666 trades sans frais → +0,07 pb par trade ; avec les frais → −99,4 %.
* **Vendre avant / racheter après** (sur position détenue) : hors échantillon −1,3 pb par trade
  même sans frais.
* Référence : **conserver PUST de 2010 à 2026 a fait +1 473 %**.

Conclusion : avec ces frais, aucune stratégie intraday testée n'a d'avantage, et il faudrait un
avantage brut ~10 à 20 fois supérieur au meilleur signal mesuré pour couvrir les coûts.

### Sur un mois de vraies barres Yahoo (02/11 → 25/11/2026, ancien barème « Découverte »)

ORB sur PSP5, 18 séances : 14 trades, P&L net −445,84 € dont 388,19 € de courtage, P&L brut −23,30 €
([détail](docs/results/2026-11/)). Échantillon non significatif.

## Limites connues

* Source de données non officielle, retardée, sans carnet d'ordres ; historique 1 min de ~30 jours.
* Spread et slippage supposés constants ; pas d'impact de marché, de file d'attente, d'exécution
  partielle, ni de rejet du courtier. L'exécution simulée est plus favorable que la réalité.
* Les barèmes de frais sont des valeurs par défaut À VÉRIFIER.
* Une seule stratégie, un seul instrument par défaut ; positions sur plusieurs symboles traitées
  séquentiellement dans un même tour de boucle.
* Le mode paper en direct décide sur des données retardées d'~15 min.
* Le mode manuel repose sur vos confirmations : une confirmation erronée fausse l'état suivi.
* Le PC doit être allumé ; aucune alerte (mail/SMS) n'est envoyée.

## Checklist avant tout passage en réel

- [ ] Vérifier **tous** les paramètres marqués À VÉRIFIER (frais, plafond, ISIN, éligibilité PEA,
      statut partenaire, spread réel aux heures de trading).
- [ ] Enregistrer des données **plusieurs mois** (`peabot record` quotidien), puis relancer backtest,
      walk-forward et sensibilité : au moins plusieurs centaines de trades hors échantillon,
      profit factor net > 1 avec marge, résultat robuste à frais × 2 et spread × 2.
- [ ] Faire tourner `peabot paper` plusieurs semaines et comparer au backtest des mêmes jours.
- [ ] Puis `peabot manual` plusieurs semaines avec de petits montants, en confirmant chaque ordre,
      et vérifier que le journal correspond aux avis d'opéré du courtier.
- [ ] Disposer d'une source de prix temps réel fiable (pas Yahoo retardé) pour les décisions.
- [ ] Ne connecter un courtier **que** via une API officielle autorisée sur PEA, CGU lues
      ([guide](docs/adding_a_broker.md)) ; jamais de scraping ni d'identifiants dans le code.
- [ ] Tester le kill switch et la sortie forcée en conditions réelles.
- [ ] N'engager que de l'argent dont la perte totale est acceptable.
- [ ] Vérifier les implications fiscales et réglementaires (retrait avant 5 ans, plafond de
      versements, nature des opérations) auprès de sources officielles.

## Ce que ce bot ne garantit pas

* **Aucune rentabilité**, ni passée ni future. Un backtest n'est pas une preuve : surapprentissage,
  biais de sélection des ETF (survivorship), données limitées et exécution simulée optimiste.
* L'exactitude des données yfinance (non officielles, retardées, parfois incomplètes).
* L'exactitude des frais : les barèmes sont des hypothèses à vérifier.
* L'éligibilité PEA des instruments : à vérifier sur les fiches officielles.
* L'exécution aux prix simulés : en réel, spread, liquidité, enchères et latence diffèrent.
* La disponibilité : panne de PC, de réseau ou de Yahoo = pas de décision (les entrées sont alors
  bloquées, et la sortie forcée se fait au dernier prix connu en simulation).
* Aucune conformité réglementaire ou fiscale : ce n'est pas un conseil en investissement.

**Risques** : financier (perte en capital, frais élevés en intraday) ; légal (automatiser un
compte sans API officielle viole les CGU du courtier — ce projet ne le fait pas et ne doit pas être
modifié pour le faire) ; sécurité (ne jamais stocker d'identifiants de compte, ne jamais publier les
dossiers `state/`, `data/`, `reports/`).

## Développement

CI locale (identique à la CI GitHub Actions) :

```bash
./scripts/check.sh
```

Elle lance `ruff check`, `ruff format --check`, `mypy` (strict, sur `src/`) et `pytest`. Les tests
réseau réels sont désactivés par défaut :

```bash
PEABOT_NETWORK_TESTS=1 pytest -k yahoo
```

Tout l'aléatoire est seedé (`backtest.seed`, `SyntheticProvider(seed=…)`, tests à graines fixes).
