-- W09-M01 : consommateur Edge Function de la file v6_missions.
-- Le travail reste dans aspace_v6.pump_workgraph_events (une seule fois, reprise par délai de visibilité).
-- Ce fichier ajoute le journal des passages et une porte d'entrée réservée à service_role.
CREATE TABLE aspace_v6.consumer_run (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  finished_at timestamptz,
  caller text NOT NULL CHECK (caller IN ('edge_function','pg_cron','manual')),
  result jsonb,
  error text,
  CHECK ((result IS NULL) <> (error IS NULL))
);
ALTER TABLE aspace_v6.consumer_run ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.consumer_run FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION public.v6_workgraph_consume(batch integer DEFAULT 32, caller text DEFAULT 'edge_function')
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $consume$
DECLARE run_id bigint; outcome jsonb; failure text;
BEGIN
  INSERT INTO aspace_v6.consumer_run(caller, error) VALUES (caller, 'running') RETURNING id INTO run_id;
  BEGIN
    outcome := aspace_v6.pump_workgraph_events(batch);
  EXCEPTION WHEN OTHERS THEN
    -- Tout le passage est annulé : aucun reçu consommé, le message redevient visible après 30 s.
    failure := SQLSTATE || ' ' || left(SQLERRM, 200);
  END;
  UPDATE aspace_v6.consumer_run
     SET finished_at = clock_timestamp(), result = outcome, error = failure
   WHERE id = run_id;
  RETURN jsonb_build_object('run', run_id, 'result', outcome, 'error', failure);
END
$consume$;
REVOKE ALL ON FUNCTION public.v6_workgraph_consume(integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_workgraph_consume(integer, text) TO service_role;
