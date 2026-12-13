\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA pgmq;
CREATE TABLE pgmq.fixture(id bigint GENERATED ALWAYS AS IDENTITY, message jsonb NOT NULL, archived boolean NOT NULL DEFAULT false);
CREATE FUNCTION pgmq.send(queue_name text, msg jsonb) RETURNS SETOF bigint LANGUAGE sql AS $s$
  INSERT INTO pgmq.fixture(message) VALUES($2) RETURNING id
$s$;
CREATE FUNCTION pgmq.read(queue_name text, vt integer, qty integer, conditional jsonb)
RETURNS TABLE(msg_id bigint,message jsonb) LANGUAGE sql AS $s$
  SELECT id,message FROM pgmq.fixture WHERE NOT archived ORDER BY id LIMIT qty
$s$;
CREATE FUNCTION pgmq.archive(queue_name text,msg_id bigint) RETURNS boolean LANGUAGE sql AS $s$
  WITH changed AS (UPDATE pgmq.fixture SET archived=true WHERE id=$2 AND NOT archived RETURNING id)
  SELECT EXISTS(SELECT 1 FROM changed)
$s$;
\ir ../../workgraph/durable_outbox.sql
DO $test$
DECLARE result jsonb;
BEGIN
  result := aspace_v6.pump_workgraph_events(100);
  IF result <> '{"queued":25,"consumed":25,"quarantined":0}'::jsonb THEN
    RAISE EXCEPTION 'unexpected first delivery %',result;
  END IF;
  IF aspace_v6.pump_workgraph_events(100) <> '{"queued":0,"consumed":0,"quarantined":0}'::jsonb THEN
    RAISE EXCEPTION 'replay dispatched a duplicate';
  END IF;
  UPDATE pgmq.fixture SET archived=false WHERE id=1;
  IF aspace_v6.pump_workgraph_events(100)->>'consumed' <> '0' THEN
    RAISE EXCEPTION 'redelivery generated a second business receipt';
  END IF;
  INSERT INTO pgmq.fixture(message) VALUES('{"schema":"unknown","private_value":"ignore"}');
  IF aspace_v6.pump_workgraph_events(100)->>'quarantined' <> '1' THEN
    RAISE EXCEPTION 'poison message was not quarantined';
  END IF;
  IF has_function_privilege('anon','aspace_v6.pump_workgraph_events(integer)','execute') THEN
    RAISE EXCEPTION 'guest can run worker';
  END IF;
END
$test$;
ROLLBACK;
