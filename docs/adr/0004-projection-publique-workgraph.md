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

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
- **Écarts avec le code.** Le texte devance le code.
  - La fonction `v6-workgraph-public` n'existe pas. La fonction existante, `supabase/functions/v6-workgraph-projection/index.ts`, exige un `Bearer`.
  - `supabase/functions/v6-project-sync/index.ts` lit `V6_GITHUB_PROJECT_TOKEN`.
  L'ADR reste « adoptée, non appliquée » tant que ces deux points subsistent.
- **Liste blanche.** La vue publique est une liste blanche de colonnes. Un test SQL en CI compare la définition de la vue à une empreinte attendue : toute nouvelle colonne fait échouer le test et passe en revue.
- **Titre public.** Le titre public est un champ distinct, `public_title`, vide par défaut. Le titre interne d'une mission n'est jamais projeté, pour qu'aucun titre ne nomme un actif privé.
- **Horloge.** L'horloge est pg_cron (ADR 0003), pas le planificateur d'Actions. GitHub réagit, il ne cadence pas. GitHub désactive aussi les workflows planifiés d'un dépôt public après 60 jours sans activité.
- **Miroir des issues.** La règle de l'amendement de l'ADR 0003 s'applique : une issue fermée par un humain n'est jamais rouverte tant que la mission est `running` ou `review`.
