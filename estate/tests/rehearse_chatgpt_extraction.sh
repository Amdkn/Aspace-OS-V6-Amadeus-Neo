#!/usr/bin/env bash
# W05-M01 (ChatGPT side) rehearsal: one row per extracted conversation, no duplicates, applied twice.
# Usage: rehearse_chatgpt_extraction.sh [manifest.json EXPECT_CONVERSATIONS]
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
MAN="${1:-estate/tests/fixture_chatgpt/manifest.json}"; EXPECT="${2:-3}"
DB="w05c_$$"; OUT="$(mktemp -d)"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$OUT"' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 -I estate/conversations/ingest_chatgpt_extraction.py "$MAN" > "$OUT/c.sql" 2> "$OUT/report.json"
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f "$OUT/c.sql" >/dev/null; done
q() { $PSQL -At -d "$DB" -c "$1"; }
CONV=$(q "SELECT count(*) FROM aspace_v6.asset WHERE provider='chatgpt' AND kind='conversation'")
OBS=$(q "SELECT count(*) FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.provider='chatgpt' AND o.source_digest ~ '^[0-9a-f]{64}$'")
DUP=$(q "SELECT count(*) FROM (SELECT asset_id FROM aspace_v6.observation GROUP BY asset_id HAVING count(*)>1) d")
COV=$(q "SELECT status FROM aspace_v6.coverage WHERE scope LIKE 'chatgpt:extraction:%'")
echo "conversations=$CONV observed_rows=$OBS duplicates=$DUP coverage=$COV"
test "$CONV" = "$EXPECT"; test "$OBS" = "$EXPECT"; test "$DUP" = 0; test "$COV" = partial
if [ "$MAN" = estate/tests/fixture_chatgpt/manifest.json ]; then
  # 0x6962bbef = 2026-01-10 UTC: the creation date is read from the id.
  test "$(q "SELECT count(*) FROM aspace_v6.observation WHERE name LIKE 'conversation created 2026-01-10%'")" = 3
  # Two files with the same conversation id must fail.
  sed 's#fixture_chatgpt/02.md#fixture_chatgpt/01.md#' "$MAN" > "$OUT/dup.json"
  if python3 -I estate/conversations/ingest_chatgpt_extraction.py "$OUT/dup.json" >/dev/null 2>&1; then echo "duplicate not caught"; exit 1; fi
fi
echo "W05-M01 ChatGPT rehearsal OK"
