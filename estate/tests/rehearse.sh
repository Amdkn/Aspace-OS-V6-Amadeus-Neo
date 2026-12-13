#!/usr/bin/env bash
# W03-M01 rehearsal: STAP-001 + collector SQL on a disposable Postgres, as the writer role.
# Usage: PSQL="psql -h HOST -U postgres" estate/tests/rehearse.sh estate/snapshots/2026-12-13.json
set -euo pipefail
snap=$1; db=w03_rehearsal_$$
PSQL=${PSQL:-psql}
$PSQL -X -v ON_ERROR_STOP=1 -d postgres -qc "CREATE DATABASE $db"
trap '$PSQL -X -d postgres -qc "DROP DATABASE IF EXISTS $db" >/dev/null' EXIT
run() { $PSQL -X -v ON_ERROR_STOP=1 -At -d $db "$@"; }

run -q -f supabase/migrations/20261211222705_stap001_estate_foundation.sql
# SEED_EXISTING=1 pre-loads the two assets already in production; they must not duplicate.
[ "${SEED_EXISTING:-0}" = 1 ] && run -qc "INSERT INTO aspace_v6.asset VALUES
 ('asset:36e515d172bbfa70357cf39d0074a61ec3fb74f022afd8590a650a8596c85003','github','Amdkn','1448227903','native_id','repository'),
 ('asset:dced4be2a2c4f159e274771bf2078ea9a6fca866a2b24a3966923a9d843771ea','supabase','observed_organizations','lzduhdqzgcuxzvdjlqqt','native_id','project')"
sql=$(mktemp); python3 -I estate/collectors/collect.py sql "$snap" > "$sql"
for pass in 1 2; do
  { echo "SET ROLE aspace_v6_writer;"; cat "$sql"; } | run -q
done
expected=$(python3 -I estate/collectors/collect.py counts "$snap")
actual=$(run -c "SELECT json_object_agg(provider,n ORDER BY provider)::text FROM (SELECT provider,count(*) n FROM aspace_v6.asset GROUP BY provider) s")
python3 -I -c "import json,sys; e,a=json.loads(sys.argv[1]),json.loads(sys.argv[2]); print('expected',e,'actual',a); sys.exit(0 if e==a else 1)" "$expected" "$actual"
test "$(run -c "SELECT count(*) FROM aspace_v6.asset a WHERE NOT EXISTS (SELECT 1 FROM aspace_v6.observation o WHERE o.asset_id=a.id AND o.source_ref LIKE 'https://%' AND o.source_digest ~ '^[0-9a-f]{64}$')")" = 0
test "$(run -c "SELECT count(*) FROM aspace_v6.observation")" = "$(run -c "SELECT count(*) FROM aspace_v6.asset")"
test "$(run -c "SELECT count(*) FROM aspace_v6.coverage WHERE status='partial'")" = 3
# The writer role cannot certify its own coverage as complete.
if run -qc "SET ROLE aspace_v6_writer; INSERT INTO aspace_v6.coverage VALUES ('x','x','complete','x','https://x',now())" 2>/dev/null; then echo "complete coverage was accepted"; exit 1; fi
echo "W03-M01 rehearsal OK: per-source counts equal, every asset has https provenance, idempotent on re-run"
