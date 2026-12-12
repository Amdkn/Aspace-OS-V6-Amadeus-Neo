-- W10 snapshot contract. Private, read-only, and not deployed by this file.
CREATE VIEW aspace_v6.workgraph_projection_v1
WITH (security_invoker = true) AS
WITH counters AS (
  SELECT g.id,
         count(m.id) FILTER (WHERE m.state = 'capture') AS capture,
         count(m.id) FILTER (WHERE m.state = 'ready') AS ready,
         count(m.id) FILTER (WHERE m.state = 'running') AS running,
         count(m.id) FILTER (WHERE m.state = 'review') AS review,
         count(m.id) FILTER (WHERE m.state = 'done') AS done,
         count(m.id) FILTER (WHERE m.state = 'blocked') AS blocked
  FROM aspace_v6.graph_node g
  LEFT JOIN aspace_v6.mission m ON m.front_id = g.id
  WHERE g.graph = 'work' AND g.kind = 'strategic_front'
    AND g.id ~ '^V6-W(0[1-9]|10)$'
  GROUP BY g.id
)
SELECT jsonb_build_object(
  'schema', 'aspace.v6.workgraph-projection.v1',
  'source', 'supabase-v6',
  'observed_at', to_char(statement_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
  'fronts', jsonb_agg(jsonb_build_object('id', id, 'counts', to_jsonb(counters) - 'id') ORDER BY id)
) AS projection
FROM counters
HAVING count(*) = 10;
REVOKE ALL ON aspace_v6.workgraph_projection_v1 FROM PUBLIC, anon, authenticated;
