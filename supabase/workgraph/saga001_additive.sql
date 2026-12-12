-- Additive candidate for SAGA-001. Reuses live W01-W10 graph nodes.
-- No modifications to WorkGraph missions, gates, or existing projections.
BEGIN;

CREATE TABLE aspace_v6.saga (
  id text PRIMARY KEY CHECK (id ~ '^S[0-9]{2}$'),
  title text NOT NULL CHECK (length(title) BETWEEN 3 AND 120),
  mandate_url text NOT NULL CHECK (mandate_url ~ '^https://')
);

CREATE TABLE aspace_v6.saga_step_template (
  phase_id text NOT NULL REFERENCES aspace_v6.graph_node(id),
  ordinal smallint NOT NULL CHECK (ordinal BETWEEN 1 AND 10),
  outcome text NOT NULL CHECK (length(outcome) BETWEEN 3 AND 200),
  PRIMARY KEY (phase_id, ordinal),
  CHECK (phase_id ~ '^V6-W(0[1-9]|10)$')
);

CREATE TABLE aspace_v6.saga_mission_link (
  saga_id text NOT NULL REFERENCES aspace_v6.saga(id),
  mission_id text NOT NULL REFERENCES aspace_v6.mission(id),
  phase_id text NOT NULL REFERENCES aspace_v6.graph_node(id),
  step_ordinal smallint,
  PRIMARY KEY (saga_id, mission_id),
  FOREIGN KEY (phase_id, step_ordinal) REFERENCES aspace_v6.saga_step_template(phase_id, ordinal),
  CHECK (phase_id ~ '^V6-W(0[1-9]|10)$' AND left(mission_id, 6) = phase_id)
);
ALTER TABLE aspace_v6.saga ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.saga_step_template ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.saga_mission_link ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.saga, aspace_v6.saga_step_template, aspace_v6.saga_mission_link
  FROM PUBLIC, anon, authenticated;
-- Service-side read only; promotion/writes require their own scoped contract.
GRANT SELECT ON aspace_v6.saga, aspace_v6.saga_step_template, aspace_v6.saga_mission_link
  TO service_role;
CREATE POLICY saga_service_read ON aspace_v6.saga FOR SELECT TO service_role USING (true);
CREATE POLICY saga_step_service_read ON aspace_v6.saga_step_template FOR SELECT TO service_role USING (true);
CREATE POLICY saga_mission_service_read ON aspace_v6.saga_mission_link FOR SELECT TO service_role USING (true);

INSERT INTO aspace_v6.saga (id,title,mandate_url)
SELECT id,title,'https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/issues/16'
FROM (VALUES
 ('S00','Genesis'),('S01','Reconquest'),('S02','Consolidation'),('S03','Industrialization'),
 ('S04','Intelligence'),('S05','Incarnation'),('S06','Economic Autonomy'),('S07','Transcendence')
) AS s(id,title);

INSERT INTO aspace_v6.saga_step_template (phase_id,ordinal,outcome) VALUES
  ('V6-W01', 1, 'Inventaire des politiques'),
  ('V6-W01', 2, 'autorité'),
  ('V6-W01', 3, 'ontologie des objets'),
  ('V6-W01', 4, 'synchronisation Project/WorkGraph'),
  ('V6-W01', 5, 'contrats'),
  ('V6-W01', 6, 'permissions'),
  ('V6-W01', 7, 'règles de release'),
  ('V6-W01', 8, 'gouvernance des workspaces'),
  ('V6-W01', 9, 'réconciliation de dérive'),
  ('V6-W01', 10, 'métriques'),
  ('V6-W02', 1, 'Réconciliation STAP-001'),
  ('V6-W02', 2, 'identités'),
  ('V6-W02', 3, 'graphes'),
  ('V6-W02', 4, 'temporalité'),
  ('V6-W02', 5, 'relations'),
  ('V6-W02', 6, 'contrats d''action'),
  ('V6-W02', 7, 'autorisation'),
  ('V6-W02', 8, 'projection sémantique'),
  ('V6-W02', 9, 'API/MCP'),
  ('V6-W02', 10, 'reconstruction vérifiée'),
  ('V6-W03', 1, 'GitHub'),
  ('V6-W03', 2, 'Vercel'),
  ('V6-W03', 3, 'Supabase'),
  ('V6-W03', 4, 'Notion'),
  ('V6-W03', 5, 'Airtable'),
  ('V6-W03', 6, 'ClickUp'),
  ('V6-W03', 7, 'Google Workspace'),
  ('V6-W03', 8, 'autres services'),
  ('V6-W03', 9, 'dépendances inter-plateformes'),
  ('V6-W03', 10, 'couverture/reconciliation'),
  ('V6-W04', 1, 'Windows'),
  ('V6-W04', 2, 'WSL'),
  ('V6-W04', 3, 'disques/archives'),
  ('V6-W04', 4, 'VPS'),
  ('V6-W04', 5, 'dépôts locaux'),
  ('V6-W04', 6, 'branches et commits non publiés'),
  ('V6-W04', 7, 'versions V0–V5'),
  ('V6-W04', 8, 'modèles/datasets/outils'),
  ('V6-W04', 9, 'déduplication non destructive'),
  ('V6-W04', 10, 'consolidation avec provenance'),
  ('V6-W05', 1, 'Exports ChatGPT'),
  ('V6-W05', 2, 'Gemini'),
  ('V6-W05', 3, 'autres conversations'),
  ('V6-W05', 4, 'Takeout YouTube'),
  ('V6-W05', 5, 'index exhaustif'),
  ('V6-W05', 6, 'métadonnées'),
  ('V6-W05', 7, 'acquisition de contenu autorisé'),
  ('V6-W05', 8, 'analyse texte/image/audio'),
  ('V6-W05', 9, 'classification multi-domaines LD01–LD08'),
  ('V6-W05', 10, 'capitalisation et réconciliation temporelle'),
  ('V6-W06', 1, 'Inventaire des candidats'),
  ('V6-W06', 2, 'provenance'),
  ('V6-W06', 3, 'licences distinctes'),
  ('V6-W06', 4, 'décomposition'),
  ('V6-W06', 5, 'sélection du mode'),
  ('V6-W06', 6, 'adaptation'),
  ('V6-W06', 7, 'tests'),
  ('V6-W06', 8, 'intégration'),
  ('V6-W06', 9, 'portabilité'),
  ('V6-W06', 10, 'promotion L0–L5 par preuves'),
  ('V6-W07', 1, 'Benchmarks et baselines'),
  ('V6-W07', 2, 'composition Fugu'),
  ('V6-W07', 3, 'SSM/récurrence'),
  ('V6-W07', 4, 'JEPA'),
  ('V6-W07', 5, 'NCM et tokenizers'),
  ('V6-W07', 6, 'Engram/PLE/Qwen'),
  ('V6-W07', 7, 'DSpark'),
  ('V6-W07', 8, 'LFM/Needle/GLiNER'),
  ('V6-W07', 9, 'Weight Space Programming autorisé'),
  ('V6-W07', 10, 'composition et évaluation intégrées'),
  ('V6-W08', 1, 'Inventaire matériel'),
  ('V6-W08', 2, 'Colab'),
  ('V6-W08', 3, 'Kaggle'),
  ('V6-W08', 4, 'AI Studio'),
  ('V6-W08', 5, 'Actions'),
  ('V6-W08', 6, 'VPS'),
  ('V6-W08', 7, 'stockage'),
  ('V6-W08', 8, 'quotas et coûts'),
  ('V6-W08', 9, 'ordonnanceur'),
  ('V6-W08', 10, 'mesure et reprise'),
  ('V6-W09', 1, 'Admission'),
  ('V6-W09', 2, 'expansion DAG'),
  ('V6-W09', 3, 'routage'),
  ('V6-W09', 4, 'délégation réelle'),
  ('V6-W09', 5, 'leases/heartbeats'),
  ('V6-W09', 6, 'exécution par lots'),
  ('V6-W09', 7, 'double vérification'),
  ('V6-W09', 8, 'merge/deploy'),
  ('V6-W09', 9, 'récupération'),
  ('V6-W09', 10, 'capitalisation et mesure de débit'),
  ('V6-W10', 1, 'Inventaire interfaces'),
  ('V6-W10', 2, 'contrat de projection'),
  ('V6-W10', 3, 'identité/accès'),
  ('V6-W10', 4, 'données réelles'),
  ('V6-W10', 5, 'Realtime'),
  ('V6-W10', 6, 'Madinat'),
  ('V6-W10', 7, 'Web Desktop/Dashboard'),
  ('V6-W10', 8, 'CLI/API'),
  ('V6-W10', 9, 'recette de production'),
  ('V6-W10', 10, 'reconstruction et évolution');
-- Exactly the Genesis baseline: fail on missing historical missions instead of
-- silently attaching future production work to Genesis. No guessed step assignment.
LOCK TABLE aspace_v6.mission, aspace_v6.mission_dependency IN SHARE MODE;
DO $guard$
BEGIN
  IF (SELECT count(*) FROM aspace_v6.mission) <> 25
     OR (SELECT count(*) FROM aspace_v6.mission_dependency) <> 26
     OR (SELECT encode(sha256(convert_to(string_agg(id, ',' ORDER BY id COLLATE "C"), 'UTF8')), 'hex')
         FROM aspace_v6.mission) IS DISTINCT FROM '95f2d2de951fc0fe0e2e35112d23ada53f43b47cb838d3f325aeb940ed0151dc'
     OR (SELECT encode(sha256(convert_to(string_agg(mission_id || '>' || prerequisite_id, ','
         ORDER BY mission_id COLLATE "C", prerequisite_id COLLATE "C"), 'UTF8')), 'hex')
         FROM aspace_v6.mission_dependency) IS DISTINCT FROM '68a4d142292aa214c4ed9a6fc38fbb2b8196114ae52390d4072db72e3b8f18f3' THEN
    RAISE EXCEPTION 'SAGA-001 historical baseline requires reconciliation';
  END IF;
END $guard$;
INSERT INTO aspace_v6.saga_mission_link (saga_id,mission_id,phase_id)
SELECT 'S00',id,front_id FROM aspace_v6.mission;


-- Read model for a later authorized adapter. Keep catalogue, mapping and
-- mission proof distinct. It inherits the caller's underlying RLS.
CREATE VIEW aspace_v6.saga_phase_projection_v1
WITH (security_invoker = true) AS
WITH templates AS (
  SELECT phase_id, count(*) AS templates
  FROM aspace_v6.saga_step_template GROUP BY phase_id
), links AS (
  SELECT l.saga_id, l.phase_id, count(*) AS missions,
         count(DISTINCT l.step_ordinal) AS assigned_stages,
         count(*) FILTER (WHERE l.step_ordinal IS NULL) AS unassigned_missions,
         count(*) FILTER (WHERE m.state = 'done' AND EXISTS (
           SELECT 1 FROM aspace_v6.mission_receipt r WHERE r.mission_id = m.id
         )) AS done_with_receipt
  FROM aspace_v6.saga_mission_link l
  JOIN aspace_v6.mission m ON m.id = l.mission_id
  GROUP BY l.saga_id, l.phase_id
)
SELECT s.id AS saga_id, t.phase_id, t.templates,
       coalesce(l.missions, 0) AS missions,
       coalesce(l.assigned_stages, 0) AS assigned_stages,
       coalesce(l.unassigned_missions, 0) AS unassigned_missions,
       coalesce(l.done_with_receipt, 0) AS done_with_receipt
FROM aspace_v6.saga s CROSS JOIN templates t
LEFT JOIN links l ON (l.saga_id, l.phase_id) = (s.id, t.phase_id);
-- No new application-role access; this is not the public/Madinat endpoint.
REVOKE ALL ON aspace_v6.saga_phase_projection_v1 FROM PUBLIC, anon, authenticated, service_role;
COMMIT;
