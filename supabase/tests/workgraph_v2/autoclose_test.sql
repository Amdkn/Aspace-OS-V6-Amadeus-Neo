\set ON_ERROR_STOP on
-- W09-M02 : répétition de la clôture automatique, données synthétiques seulement.
BEGIN;
\ir ../../workgraph/autoclose.sql
INSERT INTO aspace_v6.mission(id, front_id, title, owner_agent, wave, acceptance, needs_go)
VALUES ('V6-W09-M99','V6-W09','Synthetic autoclose mission','muse',0,'Synthetic fixture only',false),
       ('V6-W09-M98','V6-W09','Synthetic blocked mission','muse',0,'Synthetic fixture only',false);
INSERT INTO aspace_v6.mission_dependency VALUES ('V6-W09-M98','V6-W01-M03');
UPDATE aspace_v6.mission SET state = 'ready' WHERE id IN ('V6-W09-M99','V6-W09-M98');
GRANT USAGE ON SCHEMA public TO service_role;
SET LOCAL ROLE service_role;
DO $test$
DECLARE r jsonb; digest text := repeat('ab', 32); ok boolean;
BEGIN
  r := public.v6_autoclose('V6-W09-M99', 'https://github.com/example/actions/runs/1', digest);
  IF r->>'result' <> 'done' THEN RAISE EXCEPTION 'T1 %', r; END IF;
  RAISE NOTICE 'OK T1 ready -> done sans clic humain';

  -- Deuxième appel : aucun second reçu.
  r := public.v6_autoclose('V6-W09-M99', 'https://github.com/example/actions/runs/2', digest);
  IF r->>'result' <> 'already_done' THEN RAISE EXCEPTION 'T2 %', r; END IF;
  RAISE NOTICE 'OK T2 second appel sans effet';

  -- Empreinte absente : refus.
  ok := false;
  BEGIN PERFORM public.v6_autoclose('V6-W09-M98', 'https://github.com/example/actions/runs/3', 'nope');
  EXCEPTION WHEN OTHERS THEN ok := true; END;
  IF NOT ok THEN RAISE EXCEPTION 'T3 empreinte non vérifiée'; END IF;
  RAISE NOTICE 'OK T3 empreinte obligatoire';

  -- Prérequis non terminé : refus, et rien n'est écrit.
  ok := false;
  BEGIN PERFORM public.v6_autoclose('V6-W09-M98', 'https://github.com/example/actions/runs/4', digest);
  EXCEPTION WHEN OTHERS THEN ok := true; END;
  IF NOT ok THEN RAISE EXCEPTION 'T4 prérequis ignoré'; END IF;
  RAISE NOTICE 'OK T4 prérequis non terminé refusé';

  -- URL non https : refus par la contrainte du reçu.
  ok := false;
  BEGIN PERFORM public.v6_autoclose('V6-W09-M98', 'http://example.org', digest);
  EXCEPTION WHEN OTHERS THEN ok := true; END;
  IF NOT ok THEN RAISE EXCEPTION 'T5 url'; END IF;
  RAISE NOTICE 'OK T5 preuve en https obligatoire';
END
$test$;
RESET ROLE;
DO $check$
BEGIN
  IF (SELECT count(*) FROM aspace_v6.mission_receipt WHERE mission_id='V6-W09-M99' AND verified_by='ci') <> 1
     OR (SELECT string_agg(coalesce(old_state,'') || '>' || new_state, ',' ORDER BY id) FROM aspace_v6.mission_event
          WHERE mission_id='V6-W09-M99' AND event_type='state_changed') <> 'capture>ready,ready>running,running>review,review>done'
     OR (SELECT state FROM aspace_v6.mission WHERE id='V6-W09-M98') <> 'ready'
     OR EXISTS (SELECT 1 FROM aspace_v6.mission_receipt WHERE mission_id='V6-W09-M98')
     OR has_function_privilege('anon','public.v6_autoclose(text,text,text)','EXECUTE')
     OR has_function_privilege('authenticated','public.v6_autoclose(text,text,text)','EXECUTE') THEN
    RAISE EXCEPTION 'T6 journal ou droits';
  END IF;
  RAISE NOTICE 'OK T6 un reçu ci, quatre événements, rien écrit sur refus, droits service_role seuls';
  RAISE NOTICE 'OK W09-M02 clôture automatique avec reçu publié';
END
$check$;
ROLLBACK;
