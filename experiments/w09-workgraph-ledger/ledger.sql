-- Disposable W09 lab. Not a canonical migration; never apply directly to Supabase.
BEGIN;
CREATE ROLE w09_lab_owner NOLOGIN;
CREATE ROLE w09_lab_dispatcher NOLOGIN;
CREATE ROLE w09_lab_verified_ci NOLOGIN;
CREATE SCHEMA w09_lab AUTHORIZATION w09_lab_owner;
REVOKE ALL ON SCHEMA w09_lab FROM PUBLIC;
GRANT USAGE ON SCHEMA w09_lab TO w09_lab_dispatcher, w09_lab_verified_ci;

SET ROLE w09_lab_owner;
CREATE TABLE w09_lab.source_event (
    id bigint PRIMARY KEY CHECK (id > 0),
    event_type text NOT NULL,
    new_state text NOT NULL
);
CREATE TABLE w09_lab.admission (
    event_id bigint PRIMARY KEY REFERENCES w09_lab.source_event(id),
    repository_id bigint NOT NULL CHECK (repository_id = 1493262659),
    approved_head text NOT NULL CHECK (approved_head ~ '^[0-9a-f]{40}$'),
    provider_run bigint CHECK (provider_run > 0),
    evidence_sha256 text CHECK (evidence_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT both_proof_fields CHECK ((provider_run IS NULL) = (evidence_sha256 IS NULL))
);
ALTER TABLE w09_lab.source_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE w09_lab.admission ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA w09_lab FROM PUBLIC, w09_lab_dispatcher, w09_lab_verified_ci;

CREATE FUNCTION w09_lab.reserve(e bigint, repo bigint, head text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE prior w09_lab.admission%ROWTYPE;
BEGIN
    IF e IS NULL OR e <= 0 OR repo IS DISTINCT FROM 1493262659 OR head IS NULL
       OR head !~ '^[0-9a-f]{40}$' THEN RETURN 'invalid'; END IF;
    IF NOT EXISTS (SELECT 1 FROM w09_lab.source_event
                   WHERE id=e AND event_type='state_changed' AND new_state='ready')
    THEN RETURN 'not_ready'; END IF;
    INSERT INTO w09_lab.admission(event_id, repository_id, approved_head)
      VALUES(e, repo, head) ON CONFLICT (event_id) DO NOTHING
      RETURNING * INTO prior;
    IF FOUND THEN RETURN 'accepted'; END IF;
    SELECT * INTO STRICT prior FROM w09_lab.admission WHERE event_id=e;
    IF prior.approved_head <> head THEN RETURN 'conflict'; END IF;
    RETURN 'duplicate';
END $$;

CREATE FUNCTION w09_lab.record_proof(e bigint, repo bigint, head text, run_id bigint, digest text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE prior w09_lab.admission%ROWTYPE;
BEGIN
    IF e IS NULL OR e <= 0 OR repo IS DISTINCT FROM 1493262659 OR head IS NULL
       OR head !~ '^[0-9a-f]{40}$' OR run_id IS NULL OR run_id <= 0
       OR digest IS NULL OR digest !~ '^[0-9a-f]{64}$'
    THEN RETURN 'invalid'; END IF;
    SELECT * INTO prior FROM w09_lab.admission WHERE event_id=e FOR UPDATE;
    IF NOT FOUND THEN RETURN 'not_reserved'; END IF;
    IF prior.approved_head <> head THEN RETURN 'stale'; END IF;
    IF prior.provider_run IS NULL THEN
        UPDATE w09_lab.admission SET provider_run=run_id, evidence_sha256=digest WHERE event_id=e;
        RETURN 'recorded';
    END IF;
    IF prior.provider_run=run_id AND prior.evidence_sha256=digest THEN RETURN 'duplicate'; END IF;
    RETURN 'conflict';
END $$;

REVOKE ALL ON FUNCTION w09_lab.reserve(bigint,bigint,text) FROM PUBLIC;
REVOKE ALL ON FUNCTION w09_lab.record_proof(bigint,bigint,text,bigint,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION w09_lab.reserve(bigint,bigint,text) TO w09_lab_dispatcher;
GRANT EXECUTE ON FUNCTION w09_lab.record_proof(bigint,bigint,text,bigint,text) TO w09_lab_verified_ci;
RESET ROLE;

COMMIT;
