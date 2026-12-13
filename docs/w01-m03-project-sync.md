# W01-M03 — Synchro Projet GitHub ↔ Supabase

Critère : une mission créée ou changée d'état d'un côté apparaît de l'autre en moins de 5 minutes, sans saisie manuelle.

- `supabase/workgraph/project_sync.sql` : lien carte ↔ mission (`project_sync_link`), journal des passages (`project_sync_run`), plan à trois voies `v6_project_sync_plan(items)` et accusé `v6_project_sync_ack(run, acks)`. Exécution réservée à `service_role`.
- `supabase/functions/v6-project-sync/index.ts` : lit le projet n° 14 (champs `Mission ID` et `Status`), appelle le plan, crée les cartes manquantes, pousse les états, accuse réception. `{"dry_run": true}` lit seulement.
- Règles : un changement côté projet est tiré en base et passe par `mission_state` (pas de `running` sans prérequis terminés, pas de `done` sans reçu) ; un refus renvoie l'état Supabase vers la carte. Si les deux côtés changent entre deux passages, Supabase gagne et le conflit est compté. Une poussée ratée n'est pas accusée, elle est reprise au passage suivant.
- Délai : pg_cron appelle la fonction chaque minute, donc moins de 5 minutes de bout en bout.

Mise en production (lot de GO) : appliquer `project_sync.sql`, générer `v6_project_sync_secret` dans Vault (voir `shared_secrets.sql`), créer le secret Edge Function `V6_GITHUB_PROJECT_TOKEN` (jeton avec le droit `project`, fourni par le propriétaire), déployer la fonction, ajouter la tâche pg_cron, vérifier que le champ Status porte les six options `Capture, Ready, Running, Review, Done, Blocked`.

Preuve de répétition : `supabase/tests/workgraph_v2/project_sync_test.sql` (T1 à T8, `OK W01-M03`) dans la CI WorkGraph V2.
