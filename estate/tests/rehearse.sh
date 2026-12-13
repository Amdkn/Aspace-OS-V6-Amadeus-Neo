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

# W05-M02 keyless oEmbed refresh (ADR 0005), on a recorded fixture: no key, no network.
oe=$(mktemp -d)
trap '$PSQL -X -d postgres -qc "DROP DATABASE IF EXISTS $db" >/dev/null; rm -rf "$oe"' EXIT
fx=estate/tests/fixture_youtube_oembed
# The 3 synthetic videos exist as assets first, with the id rule of ingest_youtube_history.py.
python3 -I -c "import hashlib,json,sys
for v in open(sys.argv[1]).read().split():
    a='asset:'+hashlib.sha256(json.dumps(['youtube','video',v],separators=(',',':')).encode()).hexdigest()
    print(f\"INSERT INTO aspace_v6.asset VALUES ('{a}','youtube','video','{v}','native_id','video') ON CONFLICT DO NOTHING;\")" "$fx/ids.txt" > "$oe/assets.sql"
{ echo "SET ROLE aspace_v6_writer;"; cat "$oe/assets.sql"; } | run -q
# A dead proxy makes any accidental network call fail.
oembed() { http_proxy=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 \
  YOUTUBE_OEMBED_FIXTURE=$fx python3 -I estate/conversations/refresh_youtube_oembed.py "$fx/ids.txt" 2030-04-04T00:00:00+00:00 "$@"; }
oembed "$oe/state" > "$oe/o.sql" 2> "$oe/report.json"
for pass in 1 2; do { echo "SET ROLE aspace_v6_writer;"; cat "$oe/o.sql"; } | run -q; done
cat "$oe/report.json"
test "$(run -c "SELECT count(*) FROM aspace_v6.observation WHERE source_ref='youtube-oembed' AND state='oembed_available'")" = 2
test "$(run -c "SELECT count(*) FROM aspace_v6.observation WHERE source_ref='youtube-oembed' AND state='oembed_unavailable'")" = 1
test "$(run -c "SELECT name FROM aspace_v6.observation o JOIN aspace_v6.asset a ON a.id=o.asset_id WHERE a.native_id='OEMBEDFIX01' AND o.source_ref='youtube-oembed'")" = "Fixture video one: l'été synthétique · Fixture Channel A"
test "$(run -c "SELECT max(char_length(name)) FROM aspace_v6.observation WHERE source_ref='youtube-oembed'")" = 300
# Resume: a second run with the same state file asks nothing; --chunk 2 writes 2 files for 3 videos.
test "$(oembed "$oe/state" 2>&1 >/dev/null | python3 -I -c "import json,sys; r=json.load(sys.stdin); print(r['already_done'], r['requests'])")" = "3 0"
oembed "$oe/state2" --chunk 2 --out-dir "$oe/chunks" 2>/dev/null
test "$(ls "$oe/chunks")" = "$(printf 'out-0001.sql\nout-0002.sql')"
echo "OK W05-M02-OEMBED"
