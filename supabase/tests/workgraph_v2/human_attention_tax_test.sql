\set ON_ERROR_STOP on
BEGIN;
\ir ../../workgraph/human_attention_tax.sql
-- Événements synthétiques datés : une semaine avec 2 interventions sur 4 événements.
ALTER TABLE aspace_v6.mission_event DISABLE TRIGGER USER;
DELETE FROM aspace_v6.mission_event;
INSERT INTO aspace_v6.mission_event(mission_id,event_type,old_state,new_state,payload,created_at) VALUES
 ('V6-W01-M01','receipt_added',NULL,NULL,'{"verified_by":"amadeus"}','2026-12-08 15:00-05'),
 ('V6-W01-M01','receipt_added',NULL,NULL,'{"verified_by":"ci"}','2026-12-08 16:00-05'),
 ('V6-W02-M01','state_changed','blocked','ready','{"owner":"gpt"}','2026-12-09 10:00-05'),
 ('V6-W02-M01','state_changed','ready','running','{"owner":"gpt"}','2026-12-09 11:00-05'),
 ('V6-W03-M01','state_changed','capture','ready','{"owner":"amadeus"}','2026-12-15 09:00-05');
ALTER TABLE aspace_v6.mission_event ENABLE TRIGGER USER;
DO $t$
DECLARE r record;
BEGIN
  SELECT * INTO STRICT r FROM aspace_v6.human_attention_tax_weekly WHERE week = '2026-12-07';
  IF r.human_interventions <> 2 OR r.missions_touched <> 2 OR r.events_total <> 4 OR r.attention_tax <> 0.5 THEN
    RAISE EXCEPTION 'week 2026-12-07 wrong: %', r;
  END IF;
  SELECT * INTO STRICT r FROM aspace_v6.human_attention_tax_weekly WHERE week = '2026-12-14';
  IF r.human_interventions <> 1 OR r.events_total <> 1 THEN RAISE EXCEPTION 'week 2026-12-14 wrong: %', r; END IF;
  IF has_table_privilege('anon','aspace_v6.human_attention_tax_weekly','select') THEN RAISE EXCEPTION 'guest can read'; END IF;
  RAISE NOTICE 'OK W09-M03 indicateur hebdomadaire calcule depuis mission_event';
END $t$;
ROLLBACK;
