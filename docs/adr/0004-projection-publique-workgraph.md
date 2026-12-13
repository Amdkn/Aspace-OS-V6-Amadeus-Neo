# ADR 0004 — Projection publique agrégée du WorkGraph, sans jeton

Date : 2026-12-13 · Statut : adoptée · Missions : W10-M02, W01-M03

## Contexte
Madinat lit le WorkGraph avec un jeton court stocké dans Vercel ; quand il expire, l'aperçu affiche « source indisponible ». La synchro avec le projet GitHub n° 14 demandait un jeton personnel avec le droit project. Les missions, leurs identifiants et leurs états sont de la technologie, déjà publics dans le dépôt. Le patrimoine (actifs, observations, conversations) ne l'est pas.

## Décision
- Une fonction Edge `v6-workgraph-public`, sans vérification de jeton, ne sert qu'une vue en lecture : identifiant de mission, titre, état, date du dernier changement, et des compteurs agrégés. Aucune table du patrimoine n'y est jointe.
- Madinat lit cette fonction ; il n'a plus besoin de jeton.
- Synchro projet sans jeton personnel : un workflow planifié, avec le GITHUB_TOKEN natif (droit issues seulement), lit la projection publique et tient une issue par mission avec une étiquette d'état. Le projet n° 14 ajoute ces issues automatiquement et passe une carte à Done quand l'issue est fermée (règles intégrées du projet, réglées une fois dans l'interface).
- Sens retour : une issue fermée ou rouverte est tirée par Supabase selon l'ADR 0003 et passe par `mission_state`. Une carte ne fait jamais passer une mission à done sans reçu.

## Conséquences
- W10-M02 et W01-M03 ne demandent plus de jeton.
- Le délai côté GitHub dépend du planificateur d'Actions ; le workflow boucle chaque minute pendant cinq minutes pour tenir moins de cinq minutes de bout en bout.
- Toute nouvelle colonne ajoutée à la vue publique passe par une revue : rien du patrimoine n'y entre.
