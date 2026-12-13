-- Use only before Saga production evidence exists: intentionally no CASCADE.
BEGIN;
LOCK TABLE aspace_v6.saga_mission_link IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
  IF (SELECT count(*) FROM aspace_v6.saga_mission_link) <> 25
     OR EXISTS (SELECT 1 FROM aspace_v6.saga_mission_link
                WHERE saga_id <> 'S00' OR step_ordinal IS NOT NULL) THEN
    RAISE EXCEPTION 'SAGA-001 has newer assignments: preserve and reconcile before rollback';
  END IF;
END $guard$;
DROP VIEW aspace_v6.saga_phase_projection_v1;
DROP TABLE aspace_v6.saga_mission_link;
DROP TABLE aspace_v6.saga_step_template;
DROP TABLE aspace_v6.saga;
COMMIT;
