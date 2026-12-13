# W09-M01 — Consommateur Edge Function de la file v6_missions

**Ce qui existe déjà en production** : `aspace_v6.pump_workgraph_events` (file pgmq `v6_missions`,
reçu durable par événement, délai de visibilité 30 s, quarantaine), lancé par la tâche pg_cron
`v6-workgraph-internal-delivery` toutes les 5 minutes. Aucune Edge Function ne consommait la file.

**Ce que cette branche ajoute**
- `supabase/workgraph/edge_consumer.sql` : journal `aspace_v6.consumer_run` et porte
  `public.v6_workgraph_consume(batch, caller)`, exécutable par `service_role` seulement.
  Un passage en échec est entièrement annulé (aucun reçu consommé) et reste écrit dans le journal.
- `supabase/functions/v6-workgraph-consumer` : POST seulement, secret partagé
  `V6_CONSUMER_SECRET` (32 caractères minimum, comparaison à temps constant), appelle la porte.
- Test `edge_consumer_test.sql` en CI : panne simulée journalisée, reprise, 25 événements consommés
  une seule fois, rejeu vide, journal de 3 passages dont 1 en échec, droits vérifiés.

**Mise en production (lot de GO, irréversible côté prod)**
1. Appliquer `edge_consumer.sql` sur le projet V6.
2. Appliquer `shared_secrets.sql`, puis générer le secret `v6_consumer_secret` dans Vault (`vault.create_secret(encode(extensions.gen_random_bytes(32), 'hex'), 'v6_consumer_secret')`). Personne ne le tape : la fonction demande à la base s'il est bon.
3. Déployer `v6-workgraph-consumer`.
4. Remplacer la commande de la tâche pg_cron par un appel `net.http_post` vers la fonction,
   avec l'en-tête `x-v6-consumer-secret` lu depuis Vault (garder l'appel SQL direct en secours).
5. Preuve : un événement de test, puis une ligne `consumer_run` caller `edge_function` sans erreur
   et `consumed_at` rempli une seule fois.
