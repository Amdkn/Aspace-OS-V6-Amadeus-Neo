-- W06-M02 : transition S0 vérifiée qui permet de dépasser L1.
-- Un passeport ne monte que par public.v6_promote_passport, et seulement si une épreuve enregistrée
-- a été rejouée deux fois avec la même empreinte, sur une révision figée, avec une preuve en https.
-- L'insertion directe reste limitée à L0 ou L1, comme dans stap001.
CREATE TABLE IF NOT EXISTS aspace_v6.stap_level_transition (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asset_id        text NOT NULL REFERENCES aspace_v6.stap_passport(asset_id),
  from_level      smallint NOT NULL CHECK (from_level BETWEEN 0 AND 4),
  to_level        smallint NOT NULL CHECK (to_level BETWEEN 1 AND 5),
  revision        text NOT NULL CHECK (revision ~ '^[0-9a-f]{40}$'),
  batch_ref       text NOT NULL CHECK (length(batch_ref) > 0),
  trial_command   text NOT NULL,
  run_a_sha256    text NOT NULL CHECK (run_a_sha256 ~ '^[0-9a-f]{64}$'),
  run_b_sha256    text NOT NULL CHECK (run_b_sha256 ~ '^[0-9a-f]{64}$'),
  evidence_url    text NOT NULL CHECK (evidence_url ~ '^https://'),
  recorded_at     timestamptz NOT NULL DEFAULT now(),
  CHECK (to_level > from_level AND to_level - from_level <= 2)
);
ALTER TABLE aspace_v6.stap_level_transition ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.stap_level_transition FROM PUBLIC;
GRANT SELECT, INSERT ON aspace_v6.stap_level_transition TO aspace_v6_writer;
DO $p$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='aspace_v6' AND tablename='stap_level_transition' AND policyname='writer_select') THEN
    CREATE POLICY writer_select ON aspace_v6.stap_level_transition FOR SELECT TO aspace_v6_writer USING (true);
    CREATE POLICY writer_insert ON aspace_v6.stap_level_transition FOR INSERT TO aspace_v6_writer WITH CHECK (true);
  END IF;
END $p$;

ALTER TABLE aspace_v6.stap_passport DROP CONSTRAINT IF EXISTS stap_passport_current_level_check;
ALTER TABLE aspace_v6.stap_passport ADD CONSTRAINT stap_passport_current_level_check CHECK (current_level BETWEEN 0 AND 5);

CREATE OR REPLACE FUNCTION aspace_v6.stap_level_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $guard$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.current_level > 1 THEN RAISE EXCEPTION 'passeport % : création au-delà de L1 refusée', NEW.asset_id; END IF;
    RETURN NEW;
  END IF;
  IF NEW.current_level IS DISTINCT FROM OLD.current_level THEN
    IF current_setting('aspace_v6.promotion', true) IS DISTINCT FROM NEW.asset_id THEN
      RAISE EXCEPTION 'passeport % : niveau modifiable seulement par v6_promote_passport', NEW.asset_id;
    END IF;
  END IF;
  RETURN NEW;
END
$guard$;
DROP TRIGGER IF EXISTS stap_level_guard ON aspace_v6.stap_passport;
CREATE TRIGGER stap_level_guard BEFORE INSERT OR UPDATE ON aspace_v6.stap_passport
FOR EACH ROW EXECUTE FUNCTION aspace_v6.stap_level_guard();

CREATE OR REPLACE FUNCTION public.v6_promote_passport(p_asset text, p_to_level smallint)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $promote$
DECLARE p record; t record;
BEGIN
  SELECT * INTO p FROM aspace_v6.stap_passport WHERE asset_id = p_asset FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'passeport % inconnu', p_asset; END IF;
  IF p_to_level > p.target_level THEN
    RAISE EXCEPTION 'passeport % : L% dépasse la cible L%', p_asset, p_to_level, p.target_level;
  END IF;
  SELECT * INTO t FROM aspace_v6.stap_level_transition
   WHERE asset_id = p_asset AND from_level = p.current_level AND to_level = p_to_level
     AND run_a_sha256 = run_b_sha256
   ORDER BY id DESC LIMIT 1;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'passeport % : aucune épreuve reproductible L% -> L%', p_asset, p.current_level, p_to_level;
  END IF;
  PERFORM set_config('aspace_v6.promotion', p_asset, true);
  UPDATE aspace_v6.stap_passport SET current_level = p_to_level, revision = t.revision WHERE asset_id = p_asset;
  PERFORM set_config('aspace_v6.promotion', '', true);
  RETURN jsonb_build_object('asset', p_asset, 'from', p.current_level, 'to', p_to_level, 'transition', t.id, 'revision', t.revision);
END
$promote$;
REVOKE ALL ON FUNCTION public.v6_promote_passport(text, smallint) FROM PUBLIC, aspace_v6_writer;
DO $g$ DECLARE r text; BEGIN
  FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname=r) THEN
      EXECUTE format('REVOKE ALL ON aspace_v6.stap_level_transition FROM %I', r);
      EXECUTE format('REVOKE ALL ON FUNCTION public.v6_promote_passport(text, smallint) FROM %I', r);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN
    GRANT EXECUTE ON FUNCTION public.v6_promote_passport(text, smallint) TO service_role;
  END IF;
END $g$;
