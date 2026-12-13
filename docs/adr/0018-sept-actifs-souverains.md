# ADR 0018 — Les sept actifs souverains structurent V6

Date : 2026-12-13 · Statut : adoptée (principe d'Amadeus), découpage proposé

## Contexte
Amadeus pose la base de V6 : le harnais est l'actif, le modèle est une ressource remplaçable, la mémoire et les données sont en formats ouverts dans Git, le privé reste local (sa page du 7 décembre 2026, rappelée le 11 décembre). La conversation ChatGPT « Arbitrage des visions V6 » du 11 décembre 2026 en tire sept actifs souverains : « chaque nouveau modèle doit augmenter leur puissance, pas les remplacer ». La conversation « Plan d'intégration A'Space V5 » du 11 novembre 2026 ajoute la règle de survie : l'environnement de calcul d'un agent est jetable, le dépôt est la source de vérité persistante.

## Décision
V6 s'organise autour de sept actifs, chacun indépendant de tout fournisseur de modèle :

| N° | Actif | Ce qu'il porte | Siège |
| --- | --- | --- | --- |
| 01 | Constitution | L0, charte, ADR | `docs/` |
| 02 | WorkGraph | Sagas, phases, étapes, missions, actions, dépendances | Supabase `aspace_v6`, reconstructible depuis le dépôt (ADR 0016) |
| 03 | Memory Fabric | Mémoire durable : décisions, handoffs, checkpoints, sessions lues | Dépôt (public, synthétique) et registre privé |
| 04 | Holon Registry | Identité, mission, contrat, contexte, permissions et tests de chaque holon | Dépôt |
| 05 | Capability Bridge | Routeur de capacités et passerelles vers les outils (MCP, Desktop Commander souverain) | Dépôt et runtime local |
| 06 | Execution Engine | Machine à états des missions, baux, boucles (ADR 0009, 0017, 0020) | Supabase et runtimes |
| 07 | Evidence Engine | Reçus, verdicts, CI probante, benchmark de souveraineté (ADR 0012, 0015, 0022) | Dépôt et CI |

- Un agent peut perdre sa machine dix fois sans perdre une décision, une tâche ou une ligne de travail sauvegardée.
- Pas de réécriture complète de V5 : on garde ce qui satisfait déjà les invariants avec preuve, on remplace seulement ce qui empêche la souveraineté.

## Conséquences
- Chaque PR dit quel actif elle renforce ; une PR qui n'en renforce aucun doit dire pourquoi elle existe.
- Changer de modèle, de fournisseur ou d'interface ne touche aucun des sept actifs.
- Le découpage en sept est la proposition de ChatGPT ; Amadeus peut le corriger sans toucher au principe.
