# Ajouter un vrai courtier (`RealBroker`) — guide, PAS une implémentation

Ce dépôt ne contient volontairement **aucun** connecteur vers un compte réel.
Ce document décrit comment en écrire un plus tard, et surtout quoi vérifier avant.

## 0. Préalable non négociable

1. **API officielle uniquement.** Le courtier doit fournir une API de passage d'ordres documentée,
   destinée aux particuliers, et autorisée sur un compte **PEA**. À la date de rédaction, aucune API
   publique de trading n'est connue chez BoursoBank : **À VÉRIFIER** auprès du courtier.
2. **Interdits** : scraping du site ou de l'application, automatisation du navigateur, rétro-ingénierie
   d'une API privée, partage d'identifiants avec un tiers. C'est contraire aux CGU, risqué pour la
   sécurité du compte et peut entraîner sa clôture.
3. Lire les **CGU** et la **convention de compte PEA** : usage automatisé autorisé ? limites de
   fréquence ? responsabilité en cas d'erreur logicielle ?
4. Si le courtier actuel n'a pas d'API, rester en **mode manuel** (`peabot manual`) : c'est le mode
   semi-automatique prévu pour cela.

## 1. Le contrat à implémenter

`src/peabot/execution/broker.py` :

```python
class Broker(Protocol):
    def get_cash(self) -> Decimal: ...
    def get_positions(self) -> dict[str, Position]: ...
    def place_order(self, order: Order) -> OrderResult: ...
    def cancel_order(self, order_id: str) -> None: ...
```

Règles obligatoires pour toute implémentation :

* appeler `pea_hard_check(order, whitelist, positions)` **avant** tout appel réseau et renvoyer
  `REJECTED` si un motif est retourné (short, quantité non entière, hors whitelist) ;
* refuser tout achat dont le montant estimé + frais dépasse le cash **réellement disponible** ;
* `place_order` ne doit jamais lever d'exception non gérée : renvoyer `REJECTED` avec le message ;
* renvoyer `FILLED` uniquement sur confirmation d'exécution du courtier (sinon un statut
  « en attente » et une réconciliation, à l'image de `ManualBroker.refresh()`) ;
* `get_positions()` et `get_cash()` doivent refléter le compte **réel** (source de vérité = courtier),
  pas un calcul local ;
* idempotence : un même `order_id` ne doit jamais produire deux ordres (réessais réseau !).

## 2. Secrets

* Identifiants / jetons **uniquement** via variables d'environnement (ex. `PEABOT_BROKER_API_KEY`),
  chargées depuis un `.env` local (déjà ignoré par git). Jamais dans le code ni dans `config/*.yaml`.
* Jeton à privilèges minimaux, révocable, sans droit de virement.
* Ne jamais journaliser un secret (vérifier les logs JSON).

## 3. Intégration

* Ajouter `Mode.LIVE` dans `config.py` et un garde-fou **double** : valeur `mode: live` dans la config
  **et** une variable d'environnement explicite (ex. `PEABOT_I_UNDERSTAND_REAL_MONEY=yes`).
* Brancher dans `live/factory.py`, comme `PaperBroker` / `ManualBroker`. Le `TradingSession` et le
  `RiskEngine` ne changent pas : c'est tout l'intérêt de l'interface.
* Utiliser des **ordres à cours limité** plutôt qu'au marché ; prévoir la gestion des exécutions
  partielles et des rejets.
* Réconcilier au démarrage : positions du courtier vs état local ; en cas d'écart, **ne rien faire**
  et alerter.

## 4. Vérifications avant le premier ordre réel

- [ ] API officielle, CGU lues, usage automatisé explicitement autorisé sur PEA.
- [ ] Limites de requêtes connues et respectées (backoff).
- [ ] Barème de frais réel vérifié et reporté dans `config/default.yaml` (retirer les « À VÉRIFIER »).
- [ ] Éligibilité PEA et ISIN de chaque instrument vérifiés sur la fiche émetteur.
- [ ] Source de données temps réel (non retardée) — Yahoo est retardé d'environ 15 min.
- [ ] Plusieurs semaines en `manual` avec un journal cohérent avec les exécutions réelles.
- [ ] Tests d'intégration contre un environnement « sandbox » du courtier s'il existe.
- [ ] Kill switch testé en conditions réelles (`peabot kill`).
- [ ] Montant engagé que vous acceptez de perdre intégralement.
