# ADR 0030 — Les règles GO d'Amadeus appliquées par le système

Date : 2026-12-14 · Statut : Proposée

## Contexte
Amadeus a fixé deux règles. Le 13 décembre 2026 : « Fusion sans jamais rien demander » pour les PR vertes et sans conflit de V6. Et, plus largement, ce qu'on ne peut pas défaire (retirer des données, fermer des PR, supprimer des branches, dépenser, ratifier) attend son GO. Jusqu'ici, la seconde règle ne tenait que par la discipline des agents : l'autopilote des PR fusionnait tout ce qui était vert. L'extraction YouTube du 14 décembre rappelle la leçon des harnais d'agents : des crochets déterministes valent mieux que des consignes dans un prompt.

## Décision
1. `governance/go_rules.json` liste ce qui demande un GO avant fusion :
   - G1 retirer une donnée durable (journal, registre, estate, ADR, migrations, schéma de l'ontologie) ;
   - G2 migration destructive (DROP TABLE, DROP SCHEMA, DROP COLUMN, TRUNCATE, DELETE FROM) ;
   - G3 automatisme qui ferme des PR ou supprime des branches ;
   - G4 secret dans le dépôt public ;
   - G5 affaiblir une règle bloquante (la porte elle-même, l'autopilote, les CI du journal et de l'ontologie) ;
   - G6 ratifier une ADR proposée.
2. `governance/go_gate.py` lit la liste des fichiers modifiés d'une PR, jamais son code, et rend un verdict.
3. L'autopilote des PR lit la porte sur main. Une PR qui la déclenche n'est pas armée pour la fusion automatique (ou en est désarmée), reçoit un seul commentaire par commit qui dit pourquoi, et reste ouverte. Le balayage horaire applique la même porte.
4. Le GO est le libellé `authority:s0` (S0 : Amadeus seul, docs/GOUVERNANCE.md) posé par le propriétaire du dépôt. Le retirer reprend le GO.
5. Fusionner une PR verte sans conflit ne demande toujours rien. Dépenser, changer les réglages ou les règles de protection du dépôt restent hors de toute PR et donc des GO donnés à la main.
6. Les actions GO de l'ontologie (ADR 0029) et les règles de la porte sont tenues alignées par un test.

## Conséquences
- Rejouée sur les 66 PR déjà fusionnées, la porte n'en aurait retenu que trois : l'autopilote lui-même (#57, qui supprime les branches fusionnées, voulu par Amadeus) et le miroir des issues (#20, #21, qui ferme des issues). Le reste du travail continue de fusionner seul.
- Limite assumée : tous les agents écrivent aujourd'hui avec le compte GitHub d'Amadeus. La porte arrête l'erreur, pas la malveillance, puisqu'un agent pourrait poser le libellé lui-même. La vraie garantie viendra d'une identité par écrivain (ADR 0017) : la porte vérifie déjà que le libellé vient du propriétaire, et cette vérification deviendra probante dès que les agents auront leur propre identité.
- Règle pour tous les agents : ne jamais poser `authority:s0`.
