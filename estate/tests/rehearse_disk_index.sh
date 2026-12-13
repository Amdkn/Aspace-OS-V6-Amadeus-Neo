#!/usr/bin/env bash
# W04-M01 rehearsal on a synthetic tree: every file indexed with SHA-256, root digest stable, no file name in the asset SQL.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
W=$(mktemp -d); DB="w04m01_$$"
$PSQL -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$W"' EXIT
mkdir -p "$W/disk/Documents/Secret-name" "$W/disk/skip"
printf 'alpha' > "$W/disk/Documents/Secret-name/passport-scan.pdf"
printf 'beta' > "$W/disk/Documents/notes.txt"
printf 'gamma' > "$W/disk/README"
printf 'skip me' > "$W/disk/skip/cache.bin"
idx() { python3 -I estate/collectors/disk_index.py --root "$W/disk" --exclude "$W/disk/skip" --machine test-pc \
          --index "$W/index$1.jsonl" --sql "$W/assets$1.sql" --manifest "$W/manifest$1.json"; }
idx 1 >/dev/null; idx 2 >/dev/null
python3 - "$W" <<'PY'
import hashlib, json, sys
w = sys.argv[1]
m1, m2 = (json.load(open(f"{w}/manifest{i}.json")) for i in (1, 2))
assert m1["files"] == 3 and m1["unreadable"] == 0, m1
assert m1["index_root_sha256"] == m2["index_root_sha256"]
lines = open(f"{w}/index1.jsonl").read().splitlines()
assert hashlib.sha256("\n".join(lines).encode()).hexdigest() == m1["index_root_sha256"]
sql = open(f"{w}/assets1.sql").read()
for leak in ("Secret-name", "passport-scan", "notes", "Documents", "README", w):
    assert leak not in sql, leak
print("OK D1 three files, root digest stable and verifiable, no file name or path in the asset SQL")
PY
$PSQL -v ON_ERROR_STOP=1 -q -d $DB -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
$PSQL -v ON_ERROR_STOP=1 -q -d $DB -c "SET ROLE aspace_v6_writer" -f "$W/assets1.sql" >/dev/null
test "$($PSQL -At -d $DB -c "SELECT count(*) FROM aspace_v6.asset WHERE provider='disk'")" = 3
test "$($PSQL -At -d $DB -c "SELECT count(*) FROM aspace_v6.observation WHERE source_digest ~ '^[0-9a-f]{64}$'")" = 3
test "$($PSQL -At -d $DB -c "SELECT status FROM aspace_v6.coverage")" = partial
echo "OK D2 assets, observations with content SHA-256 and partial coverage accepted by the writer role"
echo "W04-M01 rehearsal OK"
