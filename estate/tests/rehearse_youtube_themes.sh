#!/usr/bin/env bash
# W05-M04 rehearsal: the theme map lands as hypotheses on the registry, replays without duplicates, keeps titles out.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
CSV=estate/tests/fixture_youtube_themes.csv; AT=2030-04-02T00:00:00+00:00
DB="w05t_$$"; OUT="$(mktemp -d)"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$OUT"' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
python3 -I estate/conversations/ingest_youtube_history.py "$CSV" fixture:youtube 2030-04-01 "$AT" > "$OUT/y.sql" 2>/dev/null
python3 -I estate/conversations/youtube_themes.py "$CSV" fixture:themes "$AT" > "$OUT/t.sql" 2> "$OUT/report.json"
# Titles stay in the source: no title of the fixture may appear in the SQL.
if grep -q -e "geometry nodes" -e "Cascadeur" -e "short film" -e "pasta" "$OUT/t.sql"; then echo "title leaked"; exit 1; fi
# Order-independent: themes before or after the history ingest, twice each.
for f in t y t y; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f "$OUT/$f.sql" >/dev/null; done
q() { $PSQL -At -d "$DB" -c "$1"; }
THEMES=$(q "SELECT count(*) FROM aspace_v6.asset WHERE kind='theme' AND scope='youtube-themes.v1'")
REL=$(q "SELECT count(*) FROM aspace_v6.asset_relation WHERE predicate='about_theme' AND status='hypothesis'")
TAGGED=$(q "SELECT count(DISTINCT from_id) FROM aspace_v6.asset_relation WHERE predicate='about_theme'")
VIDEOS=$(q "SELECT count(*) FROM aspace_v6.asset WHERE kind='video'")
INTER=$(q "SELECT count(*) FROM (SELECT r.from_id FROM aspace_v6.asset_relation r JOIN aspace_v6.asset t ON t.id=r.to_id
  WHERE r.predicate='about_theme' GROUP BY r.from_id
  HAVING bool_or(t.native_id IN ('genai_3d','ai_coding','agents_automation','llm_chat','ai_general','genai_video','genai_image','local_open'))
     AND bool_or(t.native_id IN ('blender','3d_general','animation','rigging_mocap','film_story','stylized_anime','genai_3d'))) x")
echo "themes=$THEMES relations=$REL tagged=$TAGGED videos=$VIDEOS ai_x_3d_anim=$INTER"
test "$THEMES" = 25; test "$REL" = 11; test "$TAGGED" = 3; test "$VIDEOS" = 4; test "$INTER" = 2
test "$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["videos_tagged"])' "$OUT/report.json")" = 3
echo "W05-M04 rehearsal OK"
