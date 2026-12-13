-- W09-M03 : Human Attention Tax, nombre d'interventions humaines par semaine, calculé depuis mission_event.
-- Intervention humaine (v1, règle écrite) :
--   1. un reçu vérifié par Amadeus (receipt_added, payload.verified_by = 'amadeus') ;
--   2. un changement d'état d'une mission dont Amadeus est le responsable (payload.owner = 'amadeus') ;
--   3. toute sortie de l'état blocked (un blocage levé suppose une décision humaine tant que l'acteur
--      n'est pas écrit dans l'événement) ;
--   4. tout événement dont payload.actor = 'amadeus' (champ prévu pour la suite).
CREATE VIEW aspace_v6.human_attention_tax_weekly WITH (security_invoker = true) AS
WITH e AS (
  SELECT date_trunc('week', created_at AT TIME ZONE 'America/New_York')::date AS week,
         mission_id,
         (   (event_type = 'receipt_added' AND payload->>'verified_by' = 'amadeus')
          OR (event_type = 'state_changed' AND payload->>'owner' = 'amadeus')
          OR (event_type = 'state_changed' AND old_state = 'blocked')
          OR payload->>'actor' = 'amadeus') AS human
  FROM aspace_v6.mission_event
)
SELECT week,
       count(*) FILTER (WHERE human)                         AS human_interventions,
       count(DISTINCT mission_id) FILTER (WHERE human)       AS missions_touched,
       count(*)                                              AS events_total,
       round(count(*) FILTER (WHERE human)::numeric / count(*), 4) AS attention_tax
FROM e GROUP BY week;
REVOKE ALL ON aspace_v6.human_attention_tax_weekly FROM PUBLIC, anon, authenticated;
GRANT SELECT ON aspace_v6.human_attention_tax_weekly TO service_role;
