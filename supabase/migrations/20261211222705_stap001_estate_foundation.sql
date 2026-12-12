-- STAP-001: native sovereign storage, no vendor catalog migration.
BEGIN;
CREATE SCHEMA IF NOT EXISTS aspace_v6;
CREATE SCHEMA IF NOT EXISTS aspace_semantic;
REVOKE ALL ON SCHEMA aspace_v6, aspace_semantic FROM PUBLIC;
DO $roles$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='aspace_v6_writer') THEN
  CREATE ROLE aspace_v6_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='aspace_v6_reader') THEN
  CREATE ROLE aspace_v6_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
END $roles$;
CREATE TABLE IF NOT EXISTS aspace_v6.asset (
 id text PRIMARY KEY, provider text NOT NULL, scope text NOT NULL, native_id text NOT NULL,
 identity_quality text NOT NULL CHECK(identity_quality IN ('native_id','name_locator_provisional')),
 kind text NOT NULL, UNIQUE(provider,scope,native_id)
);
CREATE TABLE IF NOT EXISTS aspace_v6.observation (
 id text PRIMARY KEY, asset_id text NOT NULL REFERENCES aspace_v6.asset(id),
 observed_at timestamptz NOT NULL, name text NOT NULL, state text,
 source_ref text NOT NULL, source_digest text NOT NULL CHECK(source_digest ~ '^[0-9a-f]{64}$')
);
CREATE TABLE IF NOT EXISTS aspace_v6.coverage (
 id text PRIMARY KEY, scope text NOT NULL, status text NOT NULL CHECK(status IN ('partial','complete','denied','not_scanned','error')),
 limitation text NOT NULL, source_ref text NOT NULL, observed_at timestamptz NOT NULL,
 CHECK(status <> 'complete' OR length(source_ref)>0)
);
CREATE TABLE IF NOT EXISTS aspace_v6.graph_node (
 id text PRIMARY KEY, graph text NOT NULL CHECK(graph IN ('work','knowledge','capability','authority','evidence')),
 asset_id text REFERENCES aspace_v6.asset(id), kind text NOT NULL, label text NOT NULL,
 status text NOT NULL CHECK(status IN ('observed','proposed','approved','verified','disputed','superseded')),
 source_ref text NOT NULL, evidence_ref text, CHECK(status <> 'verified' OR evidence_ref IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS aspace_v6.asset_relation (
 id text PRIMARY KEY, from_id text NOT NULL REFERENCES aspace_v6.asset(id),
 to_id text NOT NULL REFERENCES aspace_v6.asset(id), predicate text NOT NULL,
 status text NOT NULL CHECK(status IN ('observed','hypothesis','disputed')), source_ref text NOT NULL
);
CREATE TABLE IF NOT EXISTS aspace_v6.stap_passport (
 asset_id text PRIMARY KEY REFERENCES aspace_v6.asset(id), current_level smallint NOT NULL DEFAULT 1 CHECK(current_level BETWEEN 0 AND 1),
 target_level smallint NOT NULL CHECK(target_level BETWEEN 0 AND 5),
 upstream_url text NOT NULL, revision text, code_license text, mode text NOT NULL CHECK(mode IN ('ENCAPSULATE','EXTRACT','FORK_OWNED'))
);
-- Promotions above L1 deliberately require a separate verified S0 transition migration.
CREATE TABLE IF NOT EXISTS aspace_semantic.approved_entity (
 id text PRIMARY KEY, graph text NOT NULL CHECK(graph IN ('asset','work','knowledge','capability','authority','evidence')),
 label text NOT NULL, kind text NOT NULL, source_ref text NOT NULL, approval_ref text NOT NULL CHECK(length(approval_ref)>0)
);
-- Separate explicit allowlist; never grant reader access to private underlying tables.
REVOKE ALL ON ALL TABLES IN SCHEMA aspace_v6, aspace_semantic FROM PUBLIC, aspace_v6_reader, aspace_v6_writer;
GRANT USAGE ON SCHEMA aspace_v6 TO aspace_v6_writer;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA aspace_v6 TO aspace_v6_writer;
GRANT USAGE ON SCHEMA aspace_semantic TO aspace_v6_reader;
GRANT SELECT ON aspace_semantic.approved_entity TO aspace_v6_reader;
DO $policies$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['asset','observation','coverage','graph_node','asset_relation','stap_passport'] LOOP
  EXECUTE format('ALTER TABLE aspace_v6.%I ENABLE ROW LEVEL SECURITY',t);
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='aspace_v6' AND tablename=t AND policyname='writer_select') THEN
   EXECUTE format('CREATE POLICY writer_select ON aspace_v6.%I FOR SELECT TO aspace_v6_writer USING (true)',t);
   EXECUTE format('CREATE POLICY writer_insert ON aspace_v6.%I FOR INSERT TO aspace_v6_writer WITH CHECK (true)',t);
  END IF;
 END LOOP;
END $policies$;
ALTER TABLE aspace_semantic.approved_entity ENABLE ROW LEVEL SECURITY;
DO $reader$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='aspace_semantic' AND tablename='approved_entity' AND policyname='reader_select') THEN
  CREATE POLICY reader_select ON aspace_semantic.approved_entity FOR SELECT TO aspace_v6_reader USING (true);
 END IF;
END $reader$;
-- Remove platform default grants where such roles exist (standard Postgres remains supported).
DO $revoke$ DECLARE r text; BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN
   EXECUTE format('REVOKE ALL ON SCHEMA aspace_v6,aspace_semantic FROM %I',r);
   EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA aspace_v6,aspace_semantic FROM %I',r);
  END IF;
 END LOOP;
END $revoke$;
-- A collector cannot certify its own observations or coverage.
ALTER POLICY writer_insert ON aspace_v6.graph_node WITH CHECK (status IN ('observed','proposed','disputed') AND evidence_ref IS NULL);
ALTER POLICY writer_insert ON aspace_v6.coverage WITH CHECK (status <> 'complete');
COMMIT;
