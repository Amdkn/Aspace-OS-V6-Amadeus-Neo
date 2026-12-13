# ADR 0006 — Antigravity comme équipe de techniciens, Claude comme vérificateur

Date : 2026-12-13 · Statut : remplacée par l'[ADR 0012](0012-chaine-de-verdict.md)

## Contexte
Les agents conversationnels se sont enlisés dans des tests au lieu de livrer. Antigravity tourne sur le poste Amd-PC avec son interface en ligne de commande `agy`, qui donne accès à Gemini 4 et à Claude sans nouvelle clé, avec les accès Git déjà présents sur le poste.

## Décision
- Les tâches techniques sont confiées à `agy` en mode non interactif, une tâche par brief écrit, dans un clone dédié du dépôt, sur une branche à son nom.
- Chaque brief fixe : la mission, le critère d'acceptation, les fichiers attendus, la commande de preuve, et l'interdit (pas de secret, pas de fusion, pas de donnée du patrimoine dans le dépôt).
- Le livrable est une pull request en brouillon. Claude la vérifie (diff, preuve exécutée, règles de l'ADR 0003 et 0004) avant fusion.
- Le modèle est un paramètre du brief, pas un rôle fixe : on change de modèle sans changer le processus.

## Conséquences
- La production avance en parallèle de la vérification.
- Un échec d'agent coûte une branche, pas l'état de prod.
- Le journal de chaque délégation (brief, modèle, durée, résultat) est gardé dans le registre.

## Remplacement 2026-12-13
Le producteur et le vérificateur pouvaient être le même fournisseur, puisque `agy` fait aussi tourner Claude. L'[ADR 0012](0012-chaine-de-verdict.md) garde la production par brief et la PR en brouillon. Elle impose un rejeu sur un runner propre et un juge d'un autre fournisseur, ou l'arbitrage du propriétaire.
