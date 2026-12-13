\set ON_ERROR_STOP on
DO $proof$
DECLARE result jsonb;
BEGIN
  SELECT projection INTO result FROM aspace_v6.workgraph_projection_v1;
  IF result IS NULL OR jsonb_array_length(result->'fronts') <> 10 OR result->>'source' <> 'supabase-v6' THEN
    RAISE EXCEPTION 'Projection is not a complete V6 snapshot';
  END IF;
  IF (SELECT sum((f->'counts'->>'capture')::int) FROM jsonb_array_elements(result->'fronts') f) <> 25 THEN
    RAISE EXCEPTION 'Projection does not reflect the fixture';
  END IF;
  IF result::text ~ '"(title|owner_agent|acceptance|payload|source_ref)"' THEN
    RAISE EXCEPTION 'Projection leaks a mission field';
  END IF;
  IF has_table_privilege('anon','aspace_v6.workgraph_projection_v1','select')
     OR has_table_privilege('authenticated','aspace_v6.workgraph_projection_v1','select') THEN
    RAISE EXCEPTION 'A generic client can read the projection';
  END IF;
END;
$proof$;
