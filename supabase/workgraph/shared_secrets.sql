-- Secrets partagés entre pg_cron et les Edge Functions V6, générés et gardés dans Vault.
-- Personne ne les tape ni ne les voit : la base les crée, pg_cron les lit pour l'en-tête,
-- la fonction demande à la base si l'en-tête reçu est le bon (service_role seulement).
CREATE OR REPLACE FUNCTION public.v6_shared_secret_ok(p_name text, p_given text)
RETURNS boolean LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $ok$
DECLARE expected text;
BEGIN
  IF p_name NOT IN ('v6_consumer_secret', 'v6_project_sync_secret') OR p_given IS NULL THEN
    RETURN false;
  END IF;
  SELECT s.decrypted_secret INTO expected FROM vault.decrypted_secrets s WHERE s.name = p_name;
  IF expected IS NULL OR length(expected) < 32 THEN RETURN false; END IF;
  -- Comparaison des empreintes : même durée quel que soit le préfixe commun.
  RETURN sha256(convert_to(p_given, 'UTF8')) = sha256(convert_to(expected, 'UTF8'));
END
$ok$;
REVOKE ALL ON FUNCTION public.v6_shared_secret_ok(text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_shared_secret_ok(text, text) TO service_role;
