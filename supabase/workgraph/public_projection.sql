-- W10-M02 (ADR 0004) : projection publique du WorkGraph, lue sans jeton par la fonction Edge v6-workgraph-public.
-- Elle ne montre que la mission : identifiant, titre, état, date du dernier changement.
-- Aucune jointure vers asset, observation, asset_relation ni aucune autre table du patrimoine.
-- Ajouter une colonne ou une jointure à cette vue demande une revue : rien du patrimoine n'y entre.
CREATE VIEW aspace_v6.workgraph_public_v1
WITH (security_invoker = true) AS
SELECT m.id AS mission_id,
       m.title,
       m.state,
       m.updated_at
FROM aspace_v6.mission m;

COMMENT ON VIEW aspace_v6.workgraph_public_v1 IS
  'Projection publique (ADR 0004) : mission_id, title, state, updated_at. Toute nouvelle colonne demande une revue.';

-- Personne ne lit la vue directement : la seule porte est la fonction ci-dessous, réservée à service_role.
REVOKE ALL ON aspace_v6.workgraph_public_v1 FROM PUBLIC, anon, authenticated, service_role;

-- Porte de lecture pour la fonction Edge (clé de service injectée par la plateforme).
-- Elle rend la vue telle quelle, triée par identifiant ; les compteurs par état sont faits dans la fonction Edge.
CREATE FUNCTION public.v6_workgraph_public_read()
RETURNS TABLE(mission_id text, title text, state text, updated_at timestamptz)
LANGUAGE sql SECURITY DEFINER STABLE SET search_path = '' AS $read$
  SELECT p.mission_id, p.title, p.state, p.updated_at
  FROM aspace_v6.workgraph_public_v1 p
  ORDER BY p.mission_id;
$read$;
REVOKE ALL ON FUNCTION public.v6_workgraph_public_read() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_workgraph_public_read() TO service_role;
