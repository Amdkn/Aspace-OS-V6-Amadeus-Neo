-- W09-M02 : une mission prête va jusqu'à done sans clic humain, avec un reçu publié.
-- Appelée par un vérificateur automatique (CI GitHub Actions) avec la clé service_role, jamais par un humain.
-- Tout se joue en une transaction : reçu 'ci', puis ready -> running -> review -> done.
-- mission_state garde ses règles : un prérequis non terminé refuse running et rien n'est écrit.
CREATE FUNCTION public.v6_autoclose(p_mission text, p_evidence_url text, p_evidence_sha256 text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $close$
DECLARE current_state text; receipt bigint;
BEGIN
  SELECT state INTO current_state FROM aspace_v6.mission WHERE id = p_mission FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'mission % inconnue', p_mission; END IF;
  IF current_state = 'done' THEN
    RETURN jsonb_build_object('mission', p_mission, 'result', 'already_done');
  END IF;
  IF current_state <> 'ready' THEN
    RAISE EXCEPTION 'mission % : clôture automatique seulement depuis ready (état %)', p_mission, current_state;
  END IF;
  IF p_evidence_sha256 IS NULL OR p_evidence_sha256 !~ '^[0-9a-f]{64}$' THEN
    RAISE EXCEPTION 'mission % : empreinte SHA-256 de la preuve obligatoire', p_mission;
  END IF;
  UPDATE aspace_v6.mission SET state = 'running' WHERE id = p_mission;
  INSERT INTO aspace_v6.mission_receipt(mission_id, evidence_url, evidence_sha256, verified_by)
  VALUES (p_mission, p_evidence_url, p_evidence_sha256, 'ci') RETURNING id INTO receipt;
  UPDATE aspace_v6.mission SET state = 'review' WHERE id = p_mission;
  UPDATE aspace_v6.mission SET state = 'done' WHERE id = p_mission;
  RETURN jsonb_build_object('mission', p_mission, 'result', 'done', 'receipt', receipt);
END
$close$;
REVOKE ALL ON FUNCTION public.v6_autoclose(text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_autoclose(text, text, text) TO service_role;
