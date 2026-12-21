# ADR 0026 — Intégrer les primitives de V5 sans reconstruire de bibliothèque de modules

Date : 2026-12-14 · Statut : adoptée (mission d'Amadeus du 14 décembre 2026)

## Contexte
Amadeus demande de récupérer les modules git de V5 et de les développer autour de V6 « sans reconstruire une bibliothèque de modules mais intégrant leurs primitives et valeurs ». V5 comptait 109 sous-modules épinglés répartis en familles FKB00 à FKB08 ; c'est ce poids qui l'a figé (ADR 0007, 0014). Ce qui valait en V5 n'était pas le code des forks mais les règles qu'ils ont fait émerger : le reçu commun de la Factory, le verdict sur contrôles rejoués, l'exactement-une-fois, la présence par heartbeat, l'acceptation des fusions par (H, C, D), la veille YouTube à cinq filtres, le monde spatial unique.

## Décision
- Une primitive de V5 entre dans V6 comme **contrat** : une règle, l'actif souverain qu'elle renforce (ADR 0018), sa preuve dans le dépôt et l'agent qui la porte. Le registre `registry/primitives_v5.json` fait foi ; `docs/capacites/primitives-v5.md` le donne à lire.
- Aucun sous-module, aucun arbre `01_Forkable` ou `02_Factory` n'entre dans V6. Un code externe n'entre que par passeport STAP (ADR 0007).
- Trois statuts : *présent* (V6 tient déjà la règle, preuve citée), *contrat* (règle posée, mesure à brancher), *à porter* (mission ouverte). Un statut *présent* ou *contrat* sans référence existante fait échouer la CI.
- Premier inventaire : 22 primitives, 11 présentes, 7 en contrat, 4 à porter (reçu complet, boucle d'apprentissage, veille à cinq filtres, vue spatiale du WorkGraph).

## Conséquences
- Porter une primitive, c'est changer son statut avec la preuve, jamais importer un dossier V5.
- Les missions à porter sont réparties par rôle : Antigravity code, Muse cherche, Dot relit (ADR 0023).
- Actifs renforcés : Constitution et Holon Registry. Preuve : `registry/tests/test_primitives_v5.py`.


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

La réutilisation par primitive est une stratégie d'assimilation, pas une interdiction d'adapter une intégration native déjà opérationnelle. Pour tout module repris ou adapté : contrat, licence, dépendances, tests de conformité, preuves et voie de remplacement. La sélection d'un fournisseur, modèle ou outil se fonde sur ses capacités effectivement accessibles, les coûts et les résultats vérifiés, non sur un rôle figé. La portabilité des contrats et l'usage intelligent des capacités natives sont compatibles ; ne pas réimplémenter une capacité uniquement pour respecter une préférence abstraite.
