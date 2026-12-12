\set ON_ERROR_STOP on
BEGIN;
INSERT INTO aspace_v6.projection_authority(scope, token_digest, expires_at)
VALUES ('madinat-workgraph', repeat('a', 64), statement_timestamp() + interval '1 minute');

DO $test$
BEGIN
  IF public.v6_madinat_projection_read(repeat('a',64))->>'source' IS DISTINCT FROM 'supabase-v6' THEN
    RAISE EXCEPTION 'valid private credential did not return a V6 projection';
  END IF;
  IF public.v6_madinat_projection_read(repeat('b',64)) IS NOT NULL THEN
    RAISE EXCEPTION 'invalid credential returned a projection';
  END IF;
  IF has_function_privilege('anon','public.v6_madinat_projection_read(text)','execute')
     OR has_function_privilege('authenticated','public.v6_madinat_projection_read(text)','execute')
     OR NOT has_function_privilege('service_role','public.v6_madinat_projection_read(text)','execute')
     OR has_table_privilege('service_role','aspace_v6.projection_authority','select') THEN
    RAISE EXCEPTION 'projection ACL too broad or backend permission absent';
  END IF;
END;
$test$;
UPDATE aspace_v6.projection_authority SET expires_at = statement_timestamp() - interval '1 second';
DO $expiry$
BEGIN
  IF public.v6_madinat_projection_read(repeat('a',64)) IS NOT NULL THEN RAISE EXCEPTION 'invalid expiry'; END IF;
END;
$expiry$;
ROLLBACK;
