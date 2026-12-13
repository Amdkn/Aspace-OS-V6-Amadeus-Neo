#!/usr/bin/env bash
# W05-M01 rehearsal: one row per exported exchange (date, source, sha256), no duplicates, applied twice.
# Usage: rehearse_gemini_takeout.sh [manifest.json EXPECT_EXCHANGES EXPECT_SESSIONS]
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
MAN="${1:-estate/tests/fixture_gemini/manifest.json}"
EXPECT_EX="${2:-5}"; EXPECT_SE="${3:-2}"
DB="w05_$$"; OUT="$(mktemp -d)"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$OUT"' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 -I estate/conversations/ingest_gemini_takeout.py "$MAN" > "$OUT/w05.sql" 2> "$OUT/report.json"
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f "$OUT/w05.sql" >/dev/null; done
q() { $PSQL -At -d "$DB" -c "$1"; }
EX=$(q "SELECT count(*) FROM aspace_v6.asset WHERE kind='conversation_exchange'")
OB=$(q "SELECT count(*) FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.kind='conversation_exchange' AND o.source_digest ~ '^[0-9a-f]{64}$' AND o.source_ref <> '' AND o.observed_at IS NOT NULL")
DUP=$(q "SELECT count(*) FROM (SELECT asset_id FROM aspace_v6.observation GROUP BY asset_id HAVING count(*)>1) d")
SE=$(q "SELECT count(*) FROM aspace_v6.asset WHERE kind='conversation'")
ORPHAN=$(q "SELECT count(*) FROM aspace_v6.asset_relation r LEFT JOIN aspace_v6.asset a ON a.id=r.from_id LEFT JOIN aspace_v6.asset b ON b.id=r.to_id WHERE a.id IS NULL OR b.id IS NULL")
COV=$(q "SELECT status||'/'||(limitation LIKE 'checks passed:%') FROM aspace_v6.coverage WHERE scope LIKE 'gemini:takeout:%'")
echo "exchanges=$EX observed_rows=$OB duplicates=$DUP conversations=$SE orphans=$ORPHAN coverage=$COV"
test "$EX" = "$EXPECT_EX"; test "$OB" = "$EXPECT_EX"; test "$DUP" = 0; test "$SE" = "$EXPECT_SE"; test "$ORPHAN" = 0; test "$COV" = partial/true
if [ "$MAN" = estate/tests/fixture_gemini/manifest.json ]; then
  # DST check: 30 mars 2030 23:10 EDT = 03:10 UTC next day; 9 mars 2030 01:30 EST = 06:30 UTC.
  test "$(q "SELECT observed_at AT TIME ZONE 'UTC' FROM aspace_v6.observation WHERE name='exchange #1'")" = "2030-03-31 03:10:00"
  test "$(q "SELECT observed_at AT TIME ZONE 'UTC' FROM aspace_v6.observation WHERE name='exchange #2'")" = "2030-03-09 06:30:00"
  # A wrong declared total must fail the parser.
  sed 's/Total échanges :\*\* 3/Total échanges :** 4/' estate/tests/fixture_gemini/2030-03.md > "$OUT/2030-03.md"
  sed "s#estate/tests/fixture_gemini/2030-03.md#$OUT/2030-03.md#" "$MAN" > "$OUT/bad.json"
  if python3 -I estate/conversations/ingest_gemini_takeout.py "$OUT/bad.json" >/dev/null 2>&1; then echo "mismatch not caught"; exit 1; fi
fi
echo "W05-M01 rehearsal OK"
