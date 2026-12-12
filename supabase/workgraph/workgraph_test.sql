-- Synthetic fixtures only; this test is for disposable PostgreSQL.
BEGIN;
INSERT INTO aspace_v6.graph_node (id, graph, kind, label, status, source_ref)
VALUES ('work:a','work','mission','Fixture A','proposed','fixture'),
       ('work:b','work','mission','Fixture B','proposed','fixture'),
       ('knowledge:fixture','knowledge','note','Fixture knowledge','proposed','fixture');
INSERT INTO aspace_semantic.approved_entity (id, graph, label, kind, source_ref, approval_ref)
VALUES ('evidence:a','evidence','Fixture evidence','receipt','fixture','fixture-verifier'),
       ('knowledge:a','knowledge','Not evidence','note','fixture','fixture-verifier');
INSERT INTO aspace_v6.work_package (id, mandate_ref) VALUES ('work:a','fixture-authority'),('work:b','fixture-authority');
INSERT INTO aspace_v6.work_dependency VALUES ('work:b','work:a');
DO $test$ BEGIN
  BEGIN
    INSERT INTO aspace_v6.work_package (id,mandate_ref) VALUES ('knowledge:fixture','fixture');
    RAISE EXCEPTION 'non-work identity accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE aspace_v6.work_package SET state = 'capitalize' WHERE id = 'work:a';
    RAISE EXCEPTION 'missing receipt accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO aspace_v6.work_receipt VALUES ('work:a','knowledge:a',repeat('a',64));
    RAISE EXCEPTION 'non-evidence identity accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO aspace_v6.work_dependency VALUES ('work:a','work:a');
    RAISE EXCEPTION 'self dependency accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
END; $test$;
INSERT INTO aspace_v6.work_receipt VALUES ('work:a','evidence:a',repeat('a',64));
UPDATE aspace_v6.work_package SET state = 'capitalize' WHERE id = 'work:a';
DO $test$ BEGIN
  ASSERT (SELECT state='capitalize' FROM aspace_v6.work_package WHERE id='work:a');
  BEGIN
    UPDATE aspace_v6.work_package SET state = 'capitalize' WHERE id = 'work:b';
    RAISE EXCEPTION 'receipt from another mission accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    DELETE FROM aspace_v6.work_receipt WHERE work_id = 'work:a';
    RAISE EXCEPTION 'verified receipt deletion accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  ASSERT NOT has_table_privilege('aspace_v6_writer','aspace_v6.work_receipt','INSERT');
  ASSERT (SELECT bool_and(c.relrowsecurity) AND count(*) = 3
    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='aspace_v6' AND c.relname IN ('work_package','work_receipt','work_dependency'));
END; $test$;
ROLLBACK;
