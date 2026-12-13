#!/usr/bin/env bash
# W05-M02 rehearsal: every unique video has a metadata row, every entry without a video a justified status.
# Usage: rehearse_youtube_history.sh [history.csv SOURCE EXPORT OBSERVED_AT EXPECT_VIDEOS EXPECT_ENTRIES]
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
CSV="${1:-estate/tests/fixture_youtube.csv}"; SRC="${2:-fixture:youtube}"; EXP="${3:-2030-04-01}"; AT="${4:-2030-04-02T00:00:00+00:00}"
EXPECT_V="${5:-3}"; EXPECT_E="${6:-4}"
DB="w05y_$$"; OUT="$(mktemp -d)"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$OUT"' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 -I estate/conversations/ingest_youtube_history.py "$CSV" "$SRC" "$EXP" "$AT" > "$OUT/y.sql" 2> "$OUT/report.json"
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f "$OUT/y.sql" >/dev/null; done
q() { $PSQL -At -d "$DB" -c "$1"; }
V=$(q "SELECT count(*) FROM aspace_v6.asset a JOIN aspace_v6.observation o ON o.asset_id=a.id WHERE a.kind='video' AND o.state LIKE 'takeout_metadata%'")
E=$(q "SELECT count(*) FROM aspace_v6.asset a JOIN aspace_v6.observation o ON o.asset_id=a.id WHERE a.kind='watch_entry' AND o.state IN ('unavailable_removed_or_private','not_a_video_ad_redirect','not_a_video_community_post','not_a_video_external_link')")
NOROW=$(q "SELECT count(*) FROM aspace_v6.asset a LEFT JOIN aspace_v6.observation o ON o.asset_id=a.id WHERE a.kind IN ('video','watch_entry') AND o.id IS NULL")
DUP=$(q "SELECT count(*) FROM (SELECT asset_id FROM aspace_v6.observation GROUP BY asset_id HAVING count(*)>1) d")
ORPHAN=$(q "SELECT count(*) FROM aspace_v6.asset_relation r LEFT JOIN aspace_v6.asset b ON b.id=r.to_id WHERE b.id IS NULL")
echo "videos_with_metadata=$V justified_entries=$E without_row=$NOROW duplicates=$DUP orphans=$ORPHAN"
test "$V" = "$EXPECT_V"; test "$E" = "$EXPECT_E"; test "$NOROW" = 0; test "$DUP" = 0; test "$ORPHAN" = 0
if [ "$CSV" = estate/tests/fixture_youtube.csv ]; then
  test "$(q "SELECT name FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.native_id='AAAAAAAAAAA'")" = "watched 2 time(s), first 2030-03-01"
  test "$(q "SELECT state FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.native_id='CCCCCCCCCCC'")" = "takeout_metadata_no_channel"
  # 30 mars 2030 23:10 EDT = 31 mars 03:10 UTC
  test "$(q "SELECT observed_at AT TIME ZONE 'UTC' FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.native_id='AAAAAAAAAAA'")" = "2030-03-31 03:10:00"
  printf '9,2030-03-08 08:00:00,s,X,ftp://odd,,,,,Actif\n' | cat "$CSV" - > "$OUT/bad.csv"
  if python3 -I estate/conversations/ingest_youtube_history.py "$OUT/bad.csv" x 2030 "$AT" >/dev/null 2>&1; then echo "unclassified not caught"; exit 1; fi
fi
echo "W05-M02 rehearsal OK"
# Live refresh in batches of 50, against a recorded fixture: 120 ids -> 3 calls, every 10th id missing.
REP=$(YOUTUBE_API_FIXTURE=estate/tests/fixture_youtube_api python3 -I estate/conversations/refresh_youtube_api.py estate/tests/fixture_youtube_api/ids.txt 2030-04-03T00:00:00+00:00 2>&1 >/dev/null)
echo "api refresh: $REP"
test "$REP" = '{"ids": 120, "calls": 3, "available": 108, "unavailable": 12}'
echo "W05-M02 API refresh rehearsal OK"
