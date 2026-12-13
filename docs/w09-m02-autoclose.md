# W09-M02 — Clôture sans clic humain

Critère : une mission de test passe de ready à done sans clic humain, reçu publié.

- `supabase/workgraph/autoclose.sql` : `public.v6_autoclose(p_mission, p_evidence_url, p_evidence_sha256)`, réservée à `service_role`. En une transaction : reçu `verified_by = 'ci'`, puis ready → running → review → done. Les règles de `mission_state` s'appliquent (prérequis terminés, reçu avant done) ; un refus n'écrit rien ; un second appel ne crée pas de second reçu.
- `.github/workflows/w09-autoclose.yml` : à chaque fusion sur main et chaque jour, produit `evidence.txt` (commit, empreinte de l'arbre, lien du run), le publie comme artefact, puis appelle la fonction avec le lien du run et l'empreinte SHA-256. Sans les secrets, la preuve est produite et rien n'est écrit.
- Répétition : `supabase/tests/workgraph_v2/autoclose_test.sql` (T1 à T6, `OK W09-M02`).

Mise en production (lot de GO) : appliquer `autoclose.sql`, créer la mission de test `V6-W09-M99` à l'état ready, ajouter les secrets de dépôt `V6_SUPABASE_URL` et `V6_SUPABASE_SERVICE_ROLE_KEY`, fusionner.
