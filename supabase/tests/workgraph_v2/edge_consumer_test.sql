\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA pgmq;
CREATE TABLE pgmq.fixture(id bigint GENERATED ALWAYS AS IDENTITY, message jsonb NOT NULL, archived boolean NOT NULL DEFAULT false);
-- Une séquence n'est pas annulée par le rollback : elle simule une panne qui ne frappe qu'une fois.
CREATE SEQUENCE pgmq.fail_budget MINVALUE 0 START 0;
CREATE FUNCTION pgmq.send(queue_name text, msg jsonb) RETURNS SETOF bigint LANGUAGE sql AS $s$
  INSERT INTO pgmq.fixture(message) VALUES($2) RETURNING id
$s$;
CREATE FUNCTION pgmq.read(queue_name text, vt integer, qty integer, conditional jsonb)
RETURNS TABLE(msg_id bigint,message jsonb) LANGUAGE sql AS $s$
  SELECT id,message FROM pgmq.fixture WHERE NOT archived ORDER BY id LIMIT qty
$s$;
CREATE FUNCTION pgmq.archive(queue_name text,msg_id bigint) RETURNS boolean LANGUAGE plpgsql AS $s$
BEGIN
  IF nextval('pgmq.fail_budget') = 1 THEN
    RAISE EXCEPTION 'simulated archive failure';
  END IF;
  UPDATE pgmq.fixture SET archived=true WHERE id=$2 AND NOT archived;
  RETURN FOUND;
END
$s$;
\ir ../../workgraph/durable_outbox.sql
\ir ../../workgraph/edge_consumer.sql
DO $test$
DECLARE r jsonb;
BEGIN
  -- 1. Échec simulé : rien n'est consommé, le journal garde l'erreur.
  PERFORM setval('pgmq.fail_budget', 0, true);
  r := public.v6_workgraph_consume(100,'manual');
  IF r->>'error' IS NULL OR r->'result' <> 'null'::jsonb THEN RAISE EXCEPTION 'failure not journaled %', r; END IF;
  IF (SELECT count(*) FROM aspace_v6.mission_event_delivery WHERE consumed_at IS NOT NULL) <> 0 THEN
    RAISE EXCEPTION 'a failed pass left a consumed receipt';
  END IF;
  -- 2. Reprise : les 25 événements passent une fois.
  r := public.v6_workgraph_consume(100,'edge_function');
  IF r->'result' <> '{"queued":25,"consumed":25,"quarantined":0}'::jsonb THEN RAISE EXCEPTION 'retry %', r; END IF;
  -- 3. Rejeu : rien de neuf.
  r := public.v6_workgraph_consume(100,'pg_cron');
  IF r->'result' <> '{"queued":0,"consumed":0,"quarantined":0}'::jsonb THEN RAISE EXCEPTION 'replay %', r; END IF;
  IF (SELECT count(*) FROM aspace_v6.mission_event_delivery WHERE consumed_at IS NOT NULL) <> 25 THEN
    RAISE EXCEPTION 'each event must be consumed exactly once';
  END IF;
  IF (SELECT count(*) FROM aspace_v6.consumer_run WHERE finished_at IS NOT NULL) <> 3
     OR (SELECT count(*) FROM aspace_v6.consumer_run WHERE error IS NOT NULL) <> 1 THEN
    RAISE EXCEPTION 'journal must hold 3 runs, 1 failed';
  END IF;
  IF has_function_privilege('anon','public.v6_workgraph_consume(integer,text)','execute')
     OR has_function_privilege('authenticated','public.v6_workgraph_consume(integer,text)','execute')
     OR NOT has_function_privilege('service_role','public.v6_workgraph_consume(integer,text)','execute') THEN
    RAISE EXCEPTION 'consumer gate is wrong';
  END IF;
  RAISE NOTICE 'OK W09-M01 echec journalise, reprise, consommation unique, journal 3 passages';
END
$test$;
ROLLBACK;
