#!/usr/bin/env bash
# W04-M02 rehearsal: each earlier-generation repository has an asset and a relation to V6, applied twice.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
SNAP="${1:-estate/tests/fixture_generations.json}"
EXPECT_OBS="${2:-6}"; EXPECT_HYP="${3:-1}"
DB="w04_$$"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 estate/generations/link_generations.py "$SNAP" > /tmp/w04.sql
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f /tmp/w04.sql >/dev/null; done
OBS=$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.asset_relation WHERE predicate='previous_generation_of' AND status='observed'")
HYP=$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.asset_relation WHERE predicate='generation_candidate_of' AND status='hypothesis'")
ORPHAN=$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.asset_relation r LEFT JOIN aspace_v6.asset a ON a.id=r.from_id LEFT JOIN aspace_v6.asset b ON b.id=r.to_id WHERE a.id IS NULL OR b.id IS NULL")
TARGETS=$($PSQL -At -d "$DB" -c "SELECT count(DISTINCT to_id) FROM aspace_v6.asset_relation")
echo "previous_generation_of=$OBS generation_candidate_of=$HYP orphans=$ORPHAN v6_targets=$TARGETS"
test "$OBS" = "$EXPECT_OBS"; test "$HYP" = "$EXPECT_HYP"; test "$ORPHAN" = 0; test "$TARGETS" = 1
KINDS=$($PSQL -At -d "$DB" -c "SELECT string_agg(DISTINCT a.provider||'/'||a.kind, ',' ORDER BY a.provider||'/'||a.kind) FROM aspace_v6.asset_relation r JOIN aspace_v6.asset a ON a.id=r.from_id")
echo "linked kinds=$KINDS"
if [ "$SNAP" = estate/tests/fixture_generations.json ]; then test "$KINDS" = "gdrive/folder,github/repository"; fi
echo "W04-M02 rehearsal OK"
