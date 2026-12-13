#!/usr/bin/env bash
# W06-M01 rehearsal: every candidate gets a passport with level, source and next trial, applied twice.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
DB="w06_$$"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 estate/stap/passports.py estate/stap/candidates_w06.json > /tmp/w06.sql
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f /tmp/w06.sql >/dev/null; done
N=$(python3 -c "import json;print(len(json.load(open('estate/stap/candidates_w06.json'))['candidates']))")
GOT=$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.stap_passport p JOIN aspace_v6.observation o ON o.asset_id=p.asset_id JOIN aspace_v6.graph_node g ON g.asset_id=p.asset_id AND g.kind='stap_next_trial' WHERE p.upstream_url LIKE 'https://%' AND o.source_ref LIKE 'https://%'")
echo "candidates=$N passports_with_level_source_next_trial=$GOT"
test "$N" = "$GOT"
test "$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.stap_passport")" = "$N"
echo "W06-M01 rehearsal OK"
