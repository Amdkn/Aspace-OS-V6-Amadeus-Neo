-- V6 Supabase WorkGraph: reuse STAP-001 graph_node as the identity registry.
-- Work status, dependency edges and verification receipts remain private.
BEGIN;
CREATE TABLE aspace_v6.work_package (
  id text PRIMARY KEY REFERENCES aspace_v6.graph_node (id),
  mandate_ref text NOT NULL CHECK (length(btrim(mandate_ref)) > 0),
  state text NOT NULL DEFAULT 'capture'
    CHECK (state IN ('capture','clarify','organize','reflect','engage','blocked','quarantined','cancelled','capitalize'))
);

CREATE FUNCTION aspace_v6.require_work_identity()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $workgraph$
BEGIN
  PERFORM 1 FROM aspace_v6.graph_node WHERE id = NEW.id AND graph = 'work';
  IF NOT FOUND THEN
    RAISE EXCEPTION 'work package requires an existing work graph node' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$workgraph$;
CREATE TRIGGER work_identity
BEFORE INSERT OR UPDATE OF id ON aspace_v6.work_package
FOR EACH ROW EXECUTE FUNCTION aspace_v6.require_work_identity();

CREATE TABLE aspace_v6.work_dependency (
  work_id text NOT NULL REFERENCES aspace_v6.work_package (id),
  prerequisite_id text NOT NULL REFERENCES aspace_v6.work_package (id),
  PRIMARY KEY (work_id, prerequisite_id),
  CHECK (work_id <> prerequisite_id)
);

-- Receipts reference a separate approved evidence identity; mission authors
-- have no receipt INSERT privilege in this migration.
CREATE TABLE aspace_v6.work_receipt (
  work_id text PRIMARY KEY REFERENCES aspace_v6.work_package (id),
  evidence_id text NOT NULL UNIQUE REFERENCES aspace_semantic.approved_entity (id),
  evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE FUNCTION aspace_v6.require_work_evidence()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $workgraph$
BEGIN
  PERFORM 1 FROM aspace_semantic.approved_entity WHERE id = NEW.evidence_id AND graph = 'evidence';
  IF NOT FOUND THEN
    RAISE EXCEPTION 'a work receipt requires an approved evidence identity' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$workgraph$;
CREATE TRIGGER work_receipt_evidence
BEFORE INSERT OR UPDATE ON aspace_v6.work_receipt
FOR EACH ROW EXECUTE FUNCTION aspace_v6.require_work_evidence();

CREATE FUNCTION aspace_v6.keep_work_receipt()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $workgraph$
BEGIN
  RAISE EXCEPTION 'work receipts are append-only' USING ERRCODE = '23514';
END;
$workgraph$;
CREATE TRIGGER work_receipt_append_only
BEFORE UPDATE OR DELETE ON aspace_v6.work_receipt
FOR EACH ROW EXECUTE FUNCTION aspace_v6.keep_work_receipt();

CREATE FUNCTION aspace_v6.require_work_receipt()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $workgraph$
BEGIN
  IF NEW.state = 'capitalize' AND NOT EXISTS (
    SELECT 1 FROM aspace_v6.work_receipt AS r
    JOIN aspace_semantic.approved_entity AS e ON e.id = r.evidence_id
    WHERE r.work_id = NEW.id AND e.graph = 'evidence'
  ) THEN
    RAISE EXCEPTION 'capitalization requires a receipt bound to this work package' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$workgraph$;
CREATE TRIGGER work_finish
BEFORE INSERT OR UPDATE ON aspace_v6.work_package
FOR EACH ROW EXECUTE FUNCTION aspace_v6.require_work_receipt();

ALTER TABLE aspace_v6.work_package ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.work_dependency ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.work_receipt ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.work_package, aspace_v6.work_dependency, aspace_v6.work_receipt FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION aspace_v6.require_work_identity(), aspace_v6.require_work_evidence(),
  aspace_v6.require_work_receipt(), aspace_v6.keep_work_receipt() FROM PUBLIC;
DO $revoke$ DECLARE role_name text; BEGIN
  FOREACH role_name IN ARRAY ARRAY['anon','authenticated','service_role','aspace_v6_reader','aspace_v6_writer'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = role_name) THEN
      EXECUTE format('REVOKE ALL ON aspace_v6.work_package, aspace_v6.work_dependency, aspace_v6.work_receipt FROM %I', role_name);
    END IF;
  END LOOP;
END; $revoke$;
-- No client grants, API exposure, GitHub projection or seed of live missions here.
COMMIT;
