#!/usr/bin/env bash
# Build the local replay the benchmark questions run on, from public sources of this repository.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"; DB="${1:?database name}"
run() { $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" "$@" >/dev/null; }
for r in anon authenticated service_role; do run -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='$r') THEN CREATE ROLE $r; END IF; END \$\$"; done
run -f supabase/migrations/20261211222705_stap001_estate_foundation.sql
run -f supabase/tests/workgraph_v2/fixture_fronts.sql
run -f supabase/migrations/20261212040000_workgraph_v2.sql
run -f supabase/tests/workgraph_v2/fixture_missions.sql
python3 estate/stap/passports.py estate/stap/candidates_w06.json > /tmp/bench_w06.sql
python3 estate/ontology/graphs.py estate/ontology/graphs_w02_public.json > /tmp/bench_w02.sql
run -c "SET ROLE aspace_v6_writer" -f /tmp/bench_w06.sql
run -c "SET ROLE aspace_v6_writer" -f /tmp/bench_w02.sql
