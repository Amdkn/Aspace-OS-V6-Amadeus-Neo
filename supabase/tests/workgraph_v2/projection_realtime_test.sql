\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA realtime;
CREATE TABLE realtime.fixture_calls(payload jsonb,event text,topic text,private boolean);
CREATE FUNCTION realtime.send(payload jsonb,event text,topic text,private boolean)
RETURNS void LANGUAGE sql SET search_path='' AS $stub$
  INSERT INTO realtime.fixture_calls VALUES ($1,$2,$3,$4)
$stub$;
\ir ../../workgraph/projection_realtime.sql
INSERT INTO aspace_v6.mission_event(mission_id,event_type,payload)
VALUES('V6-W01-M01','state_changed','{"private_field":"never_serialize"}');
DO $verify$
BEGIN
  IF (SELECT count(*) FROM realtime.fixture_calls WHERE private AND topic='v6:madinat:read'
      AND event='workgraph_changed' AND jsonb_typeof(payload->'sequence')='string'
      AND payload - 'sequence' = '{}'::jsonb) <> 1 OR (SELECT count(*) FROM realtime.fixture_calls) <> 1
      OR has_function_privilege('anon','aspace_v6.notify_madinat_workgraph()','execute')
  THEN RAISE EXCEPTION 'notification is missing, public, or leaking payload'; END IF;
END
$verify$;
ROLLBACK;
