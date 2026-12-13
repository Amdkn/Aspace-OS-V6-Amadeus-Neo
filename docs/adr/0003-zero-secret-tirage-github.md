# ADR 0003 — Zéro secret par défaut : Supabase tire l'API publique de GitHub

Date : 2026-12-13 · Statut : adoptée · Missions : W09-M02, W01-M03

## Contexte
La première version de W09-M02 faisait appeler Supabase par GitHub Actions avec la clé service_role stockée en secret de dépôt. Chaque secret est un geste humain, une clé à faire tourner et un point de fuite. Le dépôt V6 est public : ses exécutions d'Actions, ses issues et ses fusions se lisent sans jeton.

## Décision
- Le sens du flux s'inverse : Supabase tire GitHub, GitHub ne pousse pas vers Supabase.
- pg_cron appelle chaque minute une fonction SQL qui lit, avec pg_net et sans authentification, l'API publique de GitHub : dernière exécution réussie du workflow de preuve sur main, issues fermées.
- La preuve d'une clôture est l'URL publique de l'exécution et l'empreinte SHA-256 de (identifiant d'exécution, commit, conclusion), calculée en base.
- `v6_autoclose` reste la seule porte d'écriture et garde ses règles (prérequis terminés, reçu avant done, idempotence).
- Le workflow de preuve ne lit plus aucun secret ; il produit la preuve et s'arrête.

## Conséquences
- Plus de secret de dépôt pour W09-M02. Plus de clé service_role hors de Supabase.
- La limite de l'API non authentifiée (60 requêtes par heure et par adresse) impose un appel par minute au plus et une reprise au passage suivant si GitHub répond 403.
- Si le dépôt redevient privé, cette voie cesse ; il faudra alors l'application GitHub du dépôt, pas un jeton personnel.
