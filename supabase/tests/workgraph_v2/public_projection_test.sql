\set ON_ERROR_STOP on
-- W10-M02 (ADR 0004) : répétition de la projection publique, données synthétiques seulement (fixture des 25 missions).
BEGIN;
\ir ../../workgraph/public_projection.sql
UPDATE aspace_v6.mission SET state = 'ready'   WHERE id IN ('V6-W01-M01', 'V6-W02-M01');
UPDATE aspace_v6.mission SET state = 'blocked' WHERE id = 'V6-W10-M02';
DO $test$
DECLARE cols text; deps text;
BEGIN
  -- 1. La vue n'a que quatre colonnes, dans cet ordre.
  SELECT string_agg(column_name, ',' ORDER BY ordinal_position) INTO cols
    FROM information_schema.columns WHERE table_schema = 'aspace_v6' AND table_name = 'workgraph_public_v1';
  IF cols IS DISTINCT FROM 'mission_id,title,state,updated_at' THEN RAISE EXCEPTION 'T1 colonnes %', cols; END IF;
  RAISE NOTICE 'OK T1 quatre colonnes seulement : %', cols;

  -- 2. Elle ne lit qu'une table : aspace_v6.mission. Aucune table du patrimoine.
  SELECT string_agg(DISTINCT d.refobjid::regclass::text, ',') INTO deps
    FROM pg_rewrite w JOIN pg_depend d ON d.objid = w.oid
   WHERE w.ev_class = 'aspace_v6.workgraph_public_v1'::regclass
     AND d.refclassid = 'pg_class'::regclass AND d.refobjid <> 'aspace_v6.workgraph_public_v1'::regclass;
  IF deps IS DISTINCT FROM 'aspace_v6.mission' THEN RAISE EXCEPTION 'T2 dépendances %', deps; END IF;
  RAISE NOTICE 'OK T2 une seule table lue : %', deps;

  -- 3. Droits : personne ne lit la vue directement ; seule service_role appelle la porte de lecture.
  IF has_table_privilege('anon', 'aspace_v6.workgraph_public_v1', 'SELECT')
     OR has_table_privilege('authenticated', 'aspace_v6.workgraph_public_v1', 'SELECT')
     OR has_table_privilege('service_role', 'aspace_v6.workgraph_public_v1', 'SELECT')
     OR has_function_privilege('anon', 'public.v6_workgraph_public_read()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.v6_workgraph_public_read()', 'EXECUTE')
     OR NOT has_function_privilege('service_role', 'public.v6_workgraph_public_read()', 'EXECUTE') THEN
    RAISE EXCEPTION 'T3 droits';
  END IF;
  RAISE NOTICE 'OK T3 droits : porte réservée à service_role';
END
$test$;

GRANT USAGE ON SCHEMA public TO service_role;
SET LOCAL ROLE service_role;
DO $read$
DECLARE n int;
BEGIN
  -- 4. La porte rend toutes les missions, triées, avec le même état que la table.
  SELECT count(*) INTO n FROM public.v6_workgraph_public_read();
  IF n <> 25 THEN RAISE EXCEPTION 'T4 % lignes', n; END IF;
  IF (SELECT mission_id FROM public.v6_workgraph_public_read() LIMIT 1) <> 'V6-W01-M01' THEN RAISE EXCEPTION 'T4 tri'; END IF;
  RAISE NOTICE 'OK T4 % missions lues par service_role', n;
END
$read$;
RESET ROLE;
DO $counts$
DECLARE c jsonb; expected jsonb; bad int;
BEGIN
  -- 5. Les compteurs par état (calculés par la fonction Edge à partir de ces lignes) suivent la table.
  SELECT jsonb_object_agg(state, k) INTO c FROM (SELECT state, count(*) k FROM public.v6_workgraph_public_read() GROUP BY state) s;
  SELECT jsonb_object_agg(state, k) INTO expected FROM (SELECT state, count(*) k FROM aspace_v6.mission GROUP BY state) s;
  IF c <> expected OR c <> '{"capture":22,"ready":2,"blocked":1}'::jsonb THEN RAISE EXCEPTION 'T5 compteurs % / %', c, expected; END IF;
  SELECT count(*) INTO bad FROM public.v6_workgraph_public_read() p JOIN aspace_v6.mission m ON m.id = p.mission_id
   WHERE p.title <> m.title OR p.state <> m.state OR p.updated_at <> m.updated_at;
  IF bad <> 0 THEN RAISE EXCEPTION 'T5 % lignes différentes', bad; END IF;
  RAISE NOTICE 'OK T5 compteurs par état : %', c;
END
$counts$;

-- 6. anon ne peut pas appeler la porte.
SET LOCAL ROLE anon;
DO $anon$
DECLARE ok boolean := false;
BEGIN
  BEGIN PERFORM public.v6_workgraph_public_read();
  EXCEPTION WHEN insufficient_privilege THEN ok := true; END;
  IF NOT ok THEN RAISE EXCEPTION 'T6 anon lit la projection'; END IF;
  RAISE NOTICE 'OK T6 anon refusé';
  RAISE NOTICE 'OK W10-M02-PUBLIC projection publique : quatre colonnes, une table, porte service_role, compteurs justes';
END
$anon$;
RESET ROLE;
ROLLBACK;
