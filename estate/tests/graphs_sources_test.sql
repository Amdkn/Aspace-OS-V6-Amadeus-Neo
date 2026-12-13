-- W02-M03 : chaque graphe (knowledge, capability, authority, evidence) a au moins un type de nœud et une
-- relation peuplés depuis une source réelle, avec provenance. La provenance d'un nœud ou d'une relation est
-- un source_ref https pour lequel une observation porte le même source_ref et un SHA-256 des octets lus.
-- Sortie attendue : une ligne par graphe, puis « OK W02-M03-GRAPHS ».
\set ON_ERROR_STOP 1
\pset tuples_only on
\pset format unaligned
CREATE TEMP VIEW w02m03_check AS
WITH g(graph) AS (VALUES ('knowledge'), ('capability'), ('authority'), ('evidence')),
prov AS (SELECT DISTINCT source_ref FROM aspace_v6.observation WHERE source_digest ~ '^[0-9a-f]{64}$' AND source_ref ~ '^https://'),
n AS (SELECT gn.graph, gn.kind, gn.asset_id FROM aspace_v6.graph_node gn JOIN prov ON prov.source_ref = gn.source_ref),
r AS (SELECT DISTINCT n.graph, ar.id, ar.predicate FROM aspace_v6.asset_relation ar
      JOIN prov ON prov.source_ref = ar.source_ref
      JOIN n ON n.asset_id = ar.from_id)
SELECT g.graph,
       (SELECT count(DISTINCT kind) FROM n WHERE n.graph = g.graph) AS node_kinds,
       (SELECT count(*) FROM n WHERE n.graph = g.graph) AS nodes,
       (SELECT count(*) FROM r WHERE r.graph = g.graph) AS relations,
       (SELECT string_agg(DISTINCT predicate, ',' ORDER BY predicate) FROM r WHERE r.graph = g.graph) AS predicates
FROM g;
SELECT graph || ' node_kinds=' || node_kinds || ' nodes=' || nodes || ' relations=' || relations || ' predicates=' || coalesce(predicates, '-')
FROM w02m03_check ORDER BY graph;
DO $t$
DECLARE bad text; orphan int;
BEGIN
  SELECT string_agg(graph, ', ') INTO bad FROM w02m03_check WHERE node_kinds < 1 OR relations < 1;
  IF bad IS NOT NULL THEN RAISE EXCEPTION 'W02-M03 : graphe sans nœud ou sans relation avec provenance : %', bad; END IF;
  -- Aucun nœud des quatre graphes, ni aucune relation partant de leurs actifs, sans provenance résoluble.
  SELECT count(*) INTO orphan FROM aspace_v6.graph_node gn
   WHERE gn.graph IN ('knowledge','capability','authority','evidence')
     AND NOT EXISTS (SELECT 1 FROM aspace_v6.observation o WHERE o.source_ref = gn.source_ref AND o.source_digest ~ '^[0-9a-f]{64}$');
  IF orphan > 0 THEN RAISE EXCEPTION 'W02-M03 : % nœud(s) sans observation de provenance', orphan; END IF;
  SELECT count(*) INTO orphan FROM aspace_v6.asset_relation ar
   WHERE NOT EXISTS (SELECT 1 FROM aspace_v6.observation o WHERE o.source_ref = ar.source_ref AND o.source_digest ~ '^[0-9a-f]{64}$');
  IF orphan > 0 THEN RAISE EXCEPTION 'W02-M03 : % relation(s) sans observation de provenance', orphan; END IF;
  -- Rien d'auto-certifié.
  IF EXISTS (SELECT 1 FROM aspace_v6.graph_node WHERE status = 'verified') THEN RAISE EXCEPTION 'W02-M03 : nœud verified'; END IF;
  IF EXISTS (SELECT 1 FROM aspace_v6.coverage WHERE status = 'complete') THEN RAISE EXCEPTION 'W02-M03 : couverture complete'; END IF;
END $t$;
SELECT 'OK W02-M03-GRAPHS';
