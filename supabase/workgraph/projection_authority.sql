-- Private integration boundary. Install only after the projection and review.
-- Provision a random token in approved secrets storage, and store only its digest here.
CREATE TABLE aspace_v6.projection_authority (
  scope text PRIMARY KEY CHECK (scope = 'madinat-workgraph'),
  token_digest text NOT NULL CHECK (token_digest ~ '^[0-9a-f]{64}$'),
  expires_at timestamptz NOT NULL
);
ALTER TABLE aspace_v6.projection_authority ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.projection_authority FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION public.v6_madinat_projection_read(token_digest text)
RETURNS jsonb
LANGUAGE sql
SECURITY DEFINER STABLE
SET search_path = ''
AS $gate$
  SELECT p.projection
  FROM aspace_v6.workgraph_projection_v1 p
  WHERE $1 ~ '^[0-9a-f]{64}$'
    AND EXISTS (
      SELECT 1 FROM aspace_v6.projection_authority a
      WHERE a.scope = 'madinat-workgraph'
        AND a.expires_at > statement_timestamp()
        AND a.token_digest = $1
    );
$gate$;
REVOKE ALL ON FUNCTION public.v6_madinat_projection_read(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_madinat_projection_read(text) TO service_role;
