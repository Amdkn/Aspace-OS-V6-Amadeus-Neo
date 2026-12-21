# ADR 0014 — Fin de vie de V5 : gel, inventaire, passeports, archivage

Date : 2026-12-13 · Statut : proposée

## Contexte
V5 est déclaré remplacé, mais il tourne encore sans pilote.
- Environ 25 branches ont été poussées le 12 décembre, soit à peu près une toutes les 30 minutes.
- Une autre a été poussée le 13 décembre à 02:23 UTC.
- Aucune fusion n'a eu lieu depuis la PR #115.
- Quatre workflows planifiés sont actifs, dont `aspace-egm-jules-dispatcher.yml`, qui tourne toutes les 6 heures avec `contents: write`.
V5 consomme de la CI et du budget d'agent, et produit du travail que V6 ne voit pas. Une partie de ce travail est attendue par V6 : le rejet d'une preuve qui modifie le diff, la relecture des artefacts retenus sans réexécution, les lectures bornées en amont, le jeu figé WP01, la projection d'alignement Rock B1 sur les huit domaines B2, et `dispatch.py`, `receipt.py` et le schéma de reçu.

## Décision
Une génération remplacée est gelée, dans cet ordre.
1. **Couper les boucles.** Les quatre workflows planifiés sont désactivés, sans être supprimés. Les agents et les applications qui écrivent dans V5 perdent leur droit d'écriture. Ces gestes sont réversibles.
2. **Figer.** Une étiquette `v5-final` est posée sur `master`. Plus aucun push n'est accepté après le gel : une règle de protection couvre toutes les branches.
3. **Inventorier.** Chaque branche non fusionnée est classée dans une table d'inventaire (branche, dernier commit, objet, sort) qui vit dans V6. Chaque branche a l'un de trois sorts :
   - **porter** : l'actif devient une mission V6 et entre par passeport STAP, réécrit et testé, jamais copié ni fusionné tel quel ;
   - **clore par rapport** : une ligne dit ce qui a été appris ;
   - **abandonner** : la branche reçoit l'étiquette `archive/<branche>`.
4. **Archiver.** Le dépôt V5 passe en archivé, en lecture seule. L'archivage, la suppression de branches et la révocation définitive d'applications sont irréversibles ou presque : ils forment une seule enveloppe de GO (ADR 0008).
5. **Marquer.** Les décisions de V5 remplacées par V6 sont marquées comme telles (par exemple l'ADR-007 de V5, voir ADR 0013).
- Le gel est atteint quand trois conditions sont réunies : aucune exécution planifiée de V5 pendant 7 jours, aucun push après l'étiquette `v5-final`, et l'inventaire complet avec un sort pour chaque branche.
- La règle vaut pour toute génération future : V6 sera gelé de la même façon le jour où une V7 le remplacera.

## Conséquences
- V5 cesse de consommer et de diverger, et ce qu'il a prouvé n'est pas perdu.
- L'inventaire alimente directement l'ADR 0012 (portage du dispatch et des reçus) et la mission V6-W07 (jeu WP01).
- La structure Areas OS (LD01, B1, B2 × 8) reçoit, avec la projection Rock B1, un premier candidat de mission dans V6.

## Amendement proposé — fidélité au mandat
Inventorier les dépendances et services utiles avant de suspendre ceux qui les portent. Geler les écritures obsolètes sans interrompre les capacités encore nécessaires. Le passeport STAP autorise la réutilisation directe d'un actif compatible, avec provenance, licence, tests et preuve de non-régression ; réécrire uniquement si un écart le justifie. Aucun archivage définitif sans autorisation.
