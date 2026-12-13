# W01-M03 — Synchro Projet GitHub ↔ Supabase

Critère : une mission créée ou changée d'état d'un côté apparaît de l'autre en moins de 5 minutes, sans saisie manuelle.

Depuis l'ADR 0004, la synchro ne demande plus de jeton personnel. `supabase/workgraph/project_sync.sql` et `supabase/functions/v6-project-sync` sont remplacés par l'ADR 0004 ; ils restent dans le dépôt pour l'historique et ne sont plus déployés.

Sens Supabase → GitHub :
- `supabase/workgraph/public_projection.sql` : vue `aspace_v6.workgraph_public_v1` (mission_id, title, state, updated_at, aucune table du patrimoine) et porte de lecture `public.v6_workgraph_public_read()`, réservée à `service_role`. Ajouter une colonne demande une revue.
- `supabase/functions/v6-workgraph-public/index.ts` : fonction Edge sans vérification de jeton, GET seulement. Elle rend les missions et des compteurs par état. Lecture ouverte (CORS), cache 30 s.
- `.github/workflows/workgraph-issues-mirror.yml` : toutes les 5 minutes, cinq passages à une minute d'intervalle. Avec le `GITHUB_TOKEN` natif (droits issues en écriture, contenu en lecture), il tient une issue par mission : titre `<ID> — <titre>`, étiquettes `mission:<ID>` et `state:<état>`. L'issue est fermée quand la mission est done, rouverte si la mission est en capture, ready ou blocked. En running et en review, l'issue garde l'état qu'un humain lui a donné. Jamais deux issues pour une mission ; un passage sans changement n'écrit rien.
- Le projet n° 14 ajoute ces issues et passe la carte à Done quand l'issue est fermée, par ses règles intégrées.

Sens GitHub → Supabase (ADR 0003, `supabase/workgraph/github_pull.sql`) :
- Chaque minute, Supabase lit sans jeton les issues modifiées depuis le dernier passage.
- Une issue `mission:<ID>` fermée fait passer la mission de running à review. Jamais à done : done exige un reçu.
- Une issue rouverte ramène la mission de review à running, si ses prérequis sont terminés (règles de `mission_state`).
- Seul un vrai changement d'état de l'issue compte ; un changement de titre ou d'étiquette ne fait rien.

Délai : moins de 5 minutes dans les deux sens en régime normal. Côté GitHub, il dépend du planificateur d'Actions. Côté Supabase, le tirage s'espace à un passage toutes les deux minutes environ pour tenir la limite de 60 requêtes par heure de l'API sans jeton.

Mise en production (lot de GO) :
1. appliquer `public_projection.sql` ;
2. déployer la fonction sans vérification de jeton : `supabase functions deploy v6-workgraph-public --no-verify-jwt` ;
3. appliquer `github_pull.sql` et activer ses deux tâches pg_cron (voir `docs/w09-m02-autoclose.md`) ;
4. fusionner le workflow `workgraph-issues-mirror.yml`. La variable de dépôt `V6_PUBLIC_WORKGRAPH_URL` est facultative : l'adresse par défaut est celle du projet V6 ;
5. une seule action dans l'interface du projet n° 14 : activer les règles intégrées « Auto-add » sur ce dépôt et « Item closed → Done ».

Plus de jeton `project`, plus de secret `V6_GITHUB_PROJECT_TOKEN`, plus de secret `v6_project_sync_secret` à générer pour cette synchro.

Preuves de répétition : `supabase/tests/workgraph_v2/public_projection_test.sql` (`OK W10-M02-PUBLIC`) et `supabase/tests/workgraph_v2/github_pull_test.sql` (`OK W09-M02-PULL`).
