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

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
- **Budget.** Un appel par minute pour les exécutions, plus les issues, plus le sens retour de l'ADR 0004, dépasse la limite de 60 requêtes par heure.
- **Cadence.** Le tirage passe à toutes les trois minutes. La tâche pg_cron `v6-github-pull-request` (`'*/3 * * * *'`) envoie deux GET non authentifiées (dernier run du workflow, issues modifiées) ; la tâche `v6-github-pull-apply` (`'1-59/3 * * * *'`, décalée d'une minute) ne fait que lire les réponses, sans requête. Cela fait 40 requêtes par heure, sous la limite de 60 de GitHub, avec une marge, car l'adresse sortante de Supabase peut être partagée.
- **Un seul tireur.** Aucune autre requête non authentifiée vers GitHub ne part de Supabase hors de ce budget.
- **Adresse partagée.** L'adresse de sortie de pg_net peut être partagée avec d'autres projets. Un 403 ou un 429 n'est donc pas une erreur : le cycle est sauté jusqu'à l'heure de remise à zéro annoncée par GitHub, puis reprend.
- **Miroir des issues.** Il ne rouvre jamais une issue fermée par un humain tant que la mission est `running` ou `review`. La fermeture humaine est enregistrée comme un événement. L'état de la mission ne change que par `mission_state` et ses règles (reçu avant done).
- **Portée de la règle.** Elle devient « zéro secret tapé par un humain ». Elle couvre les secrets générés dans Vault sans saisie (commit `14587ab`).
- **Statut réel.** L'ADR n'est pas encore appliqué : `w09-autoclose.yml` (lignes 45 et 46) lit toujours `V6_SUPABASE_SERVICE_ROLE_KEY`. Il passera à « appliqué » quand ce workflow ne lira plus aucun secret (voir aussi ADR 0015).
