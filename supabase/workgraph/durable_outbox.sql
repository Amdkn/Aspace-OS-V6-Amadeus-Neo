-- Internal WorkGraph event delivery. Pure controller bookkeeping, not mission execution.
CREATE TABLE aspace_v6.mission_event_delivery (
  event_id bigint PRIMARY KEY REFERENCES aspace_v6.mission_event(id),
  msg_id bigint UNIQUE,
  enqueued_at timestamptz NOT NULL DEFAULT statement_timestamp(),
  consumed_at timestamptz
);
CREATE TABLE aspace_v6.mission_event_quarantine (
  msg_id bigint PRIMARY KEY,
  reason text NOT NULL,
  seen_at timestamptz NOT NULL DEFAULT statement_timestamp()
);
ALTER TABLE aspace_v6.mission_event_delivery ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.mission_event_quarantine ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.mission_event_delivery, aspace_v6.mission_event_quarantine FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION aspace_v6.pump_workgraph_events(batch integer DEFAULT 32)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $pump$
DECLARE
  e bigint; assigned bigint; message record;
  queued integer := 0; consumed integer := 0; quarantined integer := 0;
BEGIN
  IF batch IS NULL OR batch NOT BETWEEN 1 AND 100 THEN
    RAISE EXCEPTION 'batch must be 1 through 100' USING ERRCODE='22023';
  END IF;

  -- A durable event ID is the idempotency key, regardless of worker or wake.
  FOR e IN
     SELECT o.id FROM aspace_v6.mission_event AS o
     WHERE NOT EXISTS (SELECT 1 FROM aspace_v6.mission_event_delivery d WHERE d.event_id=o.id)
     ORDER BY o.id LIMIT batch FOR UPDATE OF o SKIP LOCKED
  LOOP
    INSERT INTO aspace_v6.mission_event_delivery(event_id) VALUES(e)
      ON CONFLICT(event_id) DO NOTHING;
    IF FOUND THEN
      SELECT id INTO STRICT assigned
      FROM pgmq.send('v6_missions',jsonb_build_object('schema','aspace.v6.event-pointer.v1','event_id',e::text)) AS id;
      IF assigned IS NULL THEN RAISE EXCEPTION 'queue did not return a receipt'; END IF;
      UPDATE aspace_v6.mission_event_delivery SET msg_id=assigned WHERE event_id=e;
      queued := queued + 1;
    END IF;
  END LOOP;

  FOR message IN SELECT q.msg_id,q.message FROM pgmq.read('v6_missions',30,batch,'{}'::jsonb) AS q
  LOOP
    SELECT event_id INTO e FROM aspace_v6.mission_event_delivery
      WHERE msg_id=message.msg_id AND event_id::text=message.message->>'event_id'
        AND message.message->>'schema'='aspace.v6.event-pointer.v1';
    IF NOT FOUND THEN
      INSERT INTO aspace_v6.mission_event_quarantine(msg_id,reason)
        VALUES (message.msg_id,'message does not match a durable dispatch receipt')
        ON CONFLICT(msg_id) DO NOTHING;
      IF FOUND THEN quarantined := quarantined + 1; END IF;
    ELSE
      UPDATE aspace_v6.mission_event_delivery SET consumed_at=statement_timestamp()
        WHERE event_id=e AND consumed_at IS NULL;
      IF FOUND THEN consumed := consumed + 1; END IF;
    END IF;
    -- Archive and the durable receipt commit in the same transaction.
    IF pgmq.archive('v6_missions',message.msg_id) IS DISTINCT FROM true THEN
      RAISE EXCEPTION 'could not confirm archive for queue message %',message.msg_id;
    END IF;
  END LOOP;

  RETURN jsonb_build_object('queued',queued,'consumed',consumed,'quarantined',quarantined);
END
$pump$;
REVOKE ALL ON FUNCTION aspace_v6.pump_workgraph_events(integer) FROM PUBLIC, anon, authenticated, service_role;
