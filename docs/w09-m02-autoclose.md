# W09-M02 — Clôture sans clic humain

Critère : une mission de test passe de ready à done sans clic humain, reçu publié.

Depuis l'ADR 0003, Supabase tire l'API publique de GitHub. GitHub ne pousse plus rien vers Supabase et aucun secret n'est utilisé.

- `supabase/workgraph/autoclose.sql` : `public.v6_autoclose(p_mission, p_evidence_url, p_evidence_sha256)`, seule porte d'écriture. En une transaction : reçu `verified_by = 'ci'`, puis ready → running → review → done. Les règles de `mission_state` s'appliquent (prérequis terminés, reçu avant done) ; un refus n'écrit rien ; un second appel ne crée pas de second reçu.
- `.github/workflows/w09-autoclose.yml` : à chaque fusion sur main et chaque jour, produit `evidence.txt` (commit, empreinte de l'arbre, lien de l'exécution) et le publie comme artefact. Il ne lit aucun secret et s'arrête là.
- `supabase/workgraph/github_pull.sql` : chaque minute, pg_cron appelle `aspace_v6.v6_github_pull_request()`, qui demande à l'API publique de GitHub, sans jeton, la dernière exécution réussie de `w09-autoclose.yml` sur main. `aspace_v6.v6_github_pull_apply()` lit la réponse : pour une exécution nouvelle, elle appelle `v6_autoclose` avec l'URL publique de l'exécution et le SHA-256 de `run_id|head_sha|conclusion`, calculé en base avec pgcrypto. Chaque exécution n'est traitée qu'une fois (`aspace_v6.github_autoclose_run`).
- La mission close est celle de `aspace_v6.github_pull_config.autoclose_mission` (`V6-W09-M99` par défaut).
- Limite de GitHub sans jeton : 60 requêtes par heure. Un passage coûte deux requêtes ; la fonction lit le quota restant dans les en-têtes et espace d'elle-même les passages. Un 403 ou un 429 est noté dans `aspace_v6.github_pull_run` et repris au passage suivant (ou à l'heure donnée par GitHub).
- Répétitions : `supabase/tests/workgraph_v2/autoclose_test.sql` (T1 à T6, `OK W09-M02`) et `supabase/tests/workgraph_v2/github_pull_test.sql` (T1 à T9, `OK W09-M02-PULL`, sans réseau).

Mise en production (lot de GO) :
1. appliquer `autoclose.sql`, puis `github_pull.sql` ;
2. créer la mission de test `V6-W09-M99` à l'état ready ;
3. activer les deux tâches pg_cron écrites en commentaire à la fin de `github_pull.sql` ;
4. fusionner sur main.

Plus aucun secret de dépôt : `V6_SUPABASE_URL` et `V6_SUPABASE_SERVICE_ROLE_KEY` ne servent plus et peuvent être supprimés des réglages du dépôt.
