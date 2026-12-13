\set ON_ERROR_STOP on
-- W01-M03 : répétition de la synchro Projet GitHub <-> Supabase sur données synthétiques.
BEGIN;
\ir ../../workgraph/project_sync.sql
DO $test$
DECLARE r jsonb; a jsonb; n int; run bigint; total int;
BEGIN
  SELECT count(*) INTO total FROM aspace_v6.mission;
  -- 1. Projet vide : une création par mission, rien d'autre.
  r := public.v6_project_sync_plan('[]'::jsonb);
  IF jsonb_array_length(r->'actions') <> total
     OR EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action' <> 'create') THEN
    RAISE EXCEPTION 'T1 attendu % créations, obtenu %', total, r;
  END IF;
  -- La fonction Edge crée les cartes puis accuse réception.
  SELECT jsonb_agg(jsonb_build_object('mission_id',x->>'mission_id','item_id','PVTI_'||(x->>'mission_id'),'state',x->>'state'))
    INTO a FROM jsonb_array_elements(r->'actions') x;
  n := public.v6_project_sync_ack((r->>'run')::bigint, a);
  IF n <> total THEN RAISE EXCEPTION 'T1 ack %', n; END IF;
  RAISE NOTICE 'OK T1 création de % cartes et accusé de réception', total;

  -- 2. Second passage identique : aucune action (idempotent).
  SELECT jsonb_agg(jsonb_build_object('item_id','PVTI_'||id,'mission_id',id,'state',state)) INTO a FROM aspace_v6.mission;
  r := public.v6_project_sync_plan(a);
  IF jsonb_array_length(r->'actions') <> 0 THEN RAISE EXCEPTION 'T2 actions inattendues %', r; END IF;
  RAISE NOTICE 'OK T2 second passage sans action';

  -- 3. Changement côté projet : W01-M01 capture -> ready est tiré dans Supabase, avec son événement.
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W01-M01' THEN jsonb_set(x,'{state}','"ready"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  r := public.v6_project_sync_plan(a);
  IF (SELECT state FROM aspace_v6.mission WHERE id='V6-W01-M01') <> 'ready'
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action'='pulled' AND x->>'mission_id'='V6-W01-M01')
     OR NOT EXISTS (SELECT 1 FROM aspace_v6.mission_event WHERE mission_id='V6-W01-M01' AND event_type='state_changed' AND new_state='ready')
     OR (SELECT synced_state FROM aspace_v6.project_sync_link WHERE mission_id='V6-W01-M01') <> 'ready' THEN
    RAISE EXCEPTION 'T3 tirage %', r;
  END IF;
  RAISE NOTICE 'OK T3 état du projet tiré dans Supabase';

  -- 4. Changement côté Supabase : W02-M01 capture -> ready est poussé vers le projet, la base suit à l'accusé.
  UPDATE aspace_v6.mission SET state='ready' WHERE id='V6-W02-M01';
  r := public.v6_project_sync_plan(a);
  IF NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x
                  WHERE x->>'action'='push' AND x->>'mission_id'='V6-W02-M01' AND x->>'state'='ready' AND x->'reason' IS NULL)
     OR jsonb_array_length(r->'actions') <> 1 THEN
    RAISE EXCEPTION 'T4 poussée %', r;
  END IF;
  -- Poussée ratée (pas d'accusé) : le passage suivant repousse, sans tirer l'ancien état.
  r := public.v6_project_sync_plan(a);
  IF (SELECT state FROM aspace_v6.mission WHERE id='V6-W02-M01') <> 'ready'
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action'='push' AND x->>'mission_id'='V6-W02-M01') THEN
    RAISE EXCEPTION 'T4 reprise %', r;
  END IF;
  PERFORM public.v6_project_sync_ack((r->>'run')::bigint, '[{"mission_id":"V6-W02-M01","item_id":"PVTI_V6-W02-M01","state":"ready"}]');
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W02-M01' THEN jsonb_set(x,'{state}','"ready"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  r := public.v6_project_sync_plan(a);
  IF jsonb_array_length(r->'actions') <> 0 THEN RAISE EXCEPTION 'T4 après accusé %', r; END IF;
  RAISE NOTICE 'OK T4 état Supabase poussé, reprise après échec, stable après accusé';

  -- 5. Règle refusée : passer W01-M02 à done depuis le projet sans reçu est refusé, Supabase repousse son état.
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W01-M02' THEN jsonb_set(x,'{state}','"done"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  r := public.v6_project_sync_plan(a);
  IF (SELECT state FROM aspace_v6.mission WHERE id='V6-W01-M02') = 'done'
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x
                     WHERE x->>'action'='push' AND x->>'mission_id'='V6-W01-M02' AND x->>'reason' LIKE 'refusé par Supabase%')
     OR (SELECT rejected FROM aspace_v6.project_sync_run WHERE id=(r->>'run')::bigint) <> 1 THEN
    RAISE EXCEPTION 'T5 refus %', r;
  END IF;
  PERFORM public.v6_project_sync_ack((r->>'run')::bigint, '[{"mission_id":"V6-W01-M02","item_id":"PVTI_V6-W01-M02","state":"capture"}]');
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W01-M02' THEN jsonb_set(x,'{state}','"capture"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  RAISE NOTICE 'OK T5 clôture sans reçu refusée depuis le projet et état repoussé';

  -- 6. Conflit : les deux côtés changent W03-M01 ; Supabase gagne et le conflit est compté.
  UPDATE aspace_v6.mission SET state='blocked' WHERE id='V6-W03-M01';
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W03-M01' THEN jsonb_set(x,'{state}','"review"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  r := public.v6_project_sync_plan(a);
  IF (SELECT state FROM aspace_v6.mission WHERE id='V6-W03-M01') <> 'blocked'
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x
                     WHERE x->>'mission_id'='V6-W03-M01' AND x->>'state'='blocked' AND x->>'reason'='conflit, Supabase gagne')
     OR (SELECT conflicts FROM aspace_v6.project_sync_run WHERE id=(r->>'run')::bigint) <> 1 THEN
    RAISE EXCEPTION 'T6 conflit %', r;
  END IF;
  PERFORM public.v6_project_sync_ack((r->>'run')::bigint, '[{"mission_id":"V6-W03-M01","item_id":"PVTI_V6-W03-M01","state":"blocked"}]');
  a := (SELECT jsonb_agg(CASE WHEN x->>'mission_id'='V6-W03-M01' THEN jsonb_set(x,'{state}','"blocked"') ELSE x END)
          FROM jsonb_array_elements(a) x);
  RAISE NOTICE 'OK T6 conflit journalisé, Supabase gagne';

  -- 7. Carte en double, carte sans mission, carte disparue.
  a := a || '[{"item_id":"PVTI_dup","mission_id":"V6-W01-M01","state":"done"},{"item_id":"PVTI_note","mission_id":null,"state":"ready"}]'::jsonb;
  a := (SELECT jsonb_agg(x) FROM jsonb_array_elements(a) x WHERE x->>'mission_id' IS DISTINCT FROM 'V6-W04-M01');
  r := public.v6_project_sync_plan(a);
  IF NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action'='duplicate' AND x->>'item_id'='PVTI_dup')
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action'='ignored' AND x->>'item_id'='PVTI_note')
     OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(r->'actions') x WHERE x->>'action'='create' AND x->>'mission_id'='V6-W04-M01')
     OR jsonb_array_length(r->'actions') <> 3
     OR (SELECT state FROM aspace_v6.mission WHERE id='V6-W01-M01') <> 'ready' THEN
    RAISE EXCEPTION 'T7 cas limites %', r;
  END IF;
  RAISE NOTICE 'OK T7 doublon signalé, carte sans mission ignorée, carte disparue recréée';

  -- 8. Droits : seuls service_role et le propriétaire exécutent ; aucun accès anonyme aux tables.
  IF has_function_privilege('anon','public.v6_project_sync_plan(jsonb)','EXECUTE')
     OR has_function_privilege('authenticated','public.v6_project_sync_ack(bigint,jsonb)','EXECUTE')
     OR NOT has_function_privilege('service_role','public.v6_project_sync_plan(jsonb)','EXECUTE')
     OR has_table_privilege('anon','aspace_v6.project_sync_link','SELECT') THEN
    RAISE EXCEPTION 'T8 droits';
  END IF;
  RAISE NOTICE 'OK T8 droits limités à service_role';
  RAISE NOTICE 'OK W01-M03 synchro projet dans les deux sens (création, tirage, poussée, reprise, refus, conflit, doublon)';
END
$test$;
ROLLBACK;
