-- Test de v6_shared_secret_ok avec une Vault simulée (PostgreSQL nu n'a pas Vault).
BEGIN;
CREATE SCHEMA IF NOT EXISTS vault;
CREATE TABLE vault.decrypted_secrets(name text PRIMARY KEY, decrypted_secret text);
INSERT INTO vault.decrypted_secrets VALUES
  ('v6_consumer_secret', repeat('a', 64)), ('v6_project_sync_secret', 'trop-court'), ('autre', repeat('b', 64));
\i supabase/workgraph/shared_secrets.sql
DO $test$
BEGIN
  IF NOT public.v6_shared_secret_ok('v6_consumer_secret', repeat('a', 64)) THEN RAISE EXCEPTION 'T1 bon secret refusé'; END IF;
  IF public.v6_shared_secret_ok('v6_consumer_secret', repeat('a', 63)) THEN RAISE EXCEPTION 'T2 mauvais secret accepté'; END IF;
  IF public.v6_shared_secret_ok('v6_consumer_secret', NULL) THEN RAISE EXCEPTION 'T3 secret vide accepté'; END IF;
  IF public.v6_shared_secret_ok('v6_project_sync_secret', 'trop-court') THEN RAISE EXCEPTION 'T4 secret court accepté'; END IF;
  IF public.v6_shared_secret_ok('autre', repeat('b', 64)) THEN RAISE EXCEPTION 'T5 nom hors liste accepté'; END IF;
  IF has_function_privilege('anon', 'public.v6_shared_secret_ok(text,text)', 'execute')
     OR has_function_privilege('authenticated', 'public.v6_shared_secret_ok(text,text)', 'execute')
     OR NOT has_function_privilege('service_role', 'public.v6_shared_secret_ok(text,text)', 'execute') THEN
    RAISE EXCEPTION 'T6 droits';
  END IF;
  RAISE NOTICE 'OK secrets partagés Vault (6 tests)';
END
$test$;
ROLLBACK;
