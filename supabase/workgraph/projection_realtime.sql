-- Emit only opaque refresh signals; do not serialize mission rows or receipts.
CREATE FUNCTION aspace_v6.notify_madinat_workgraph() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $notify$
BEGIN
  PERFORM realtime.send(jsonb_build_object('sequence', NEW.id::text), 'workgraph_changed', 'v6:madinat:read', true);
  RETURN NEW;
END
$notify$;
REVOKE ALL ON FUNCTION aspace_v6.notify_madinat_workgraph() FROM PUBLIC, anon, authenticated;
CREATE TRIGGER mission_event_madinat_signal AFTER INSERT ON aspace_v6.mission_event
FOR EACH ROW EXECUTE FUNCTION aspace_v6.notify_madinat_workgraph();
