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
# D3 generations: a clone indexed under a root label, .git skipped by name, .github kept, identity independent of the clone location.
for loc in a b; do
  mkdir -p "$W/$loc/repo/.git/objects" "$W/$loc/repo/.github/workflows" "$W/$loc/repo/src"
  printf 'packed' > "$W/$loc/repo/.git/objects/pack"
  printf 'on: push' > "$W/$loc/repo/.github/workflows/ci.yml"
  printf 'print(1)' > "$W/$loc/repo/src/main.py"
done
gen() { python3 -I estate/collectors/disk_index.py --root "$W/$1/repo" --label github:V9 --exclude-name .git \
          --scope generation:V9:github --provenance repo=fixture/Aspace_OS_V9 --provenance head=deadbeef \
          --index "$W/g$1.jsonl" --sql "$W/g$1.sql" --manifest "$W/gm$1.json" >/dev/null; }
gen a; gen b
python3 -I estate/collectors/disk_index.py --root "$W/a/repo" --exclude "$W/a/repo/.git" --machine test-pc \
  --index "$W/p.jsonl" --sql "$W/p.sql" --manifest "$W/pm.json" >/dev/null
python3 - "$W" <<'PY2'
import json, re, sys
w = sys.argv[1]
ga, gb, pm = (json.load(open(f"{w}/{n}.json")) for n in ("gma", "gmb", "pm"))
assert ga["files"] == 2 and pm["files"] == 2, (ga, pm)            # .git skipped, .github kept, both ways
assert ga["index_root_sha256"] != gb["index_root_sha256"]          # the private index keeps each real path
assert ga["content_root_sha256"] == gb["content_root_sha256"]      # ...but the labelled tree digest is location-free
ids = lambda f: sorted(re.findall(r"VALUES \('(asset:[0-9a-f]{64})','disk'", open(f).read()))
assert ids(f"{w}/ga.sql") == ids(f"{w}/gb.sql") and len(ids(f"{w}/ga.sql")) == 2
assert ga["provenance"] == {"repo": "fixture/Aspace_OS_V9", "head": "deadbeef"} and ga["by_root_label"]["github:V9"]["files"] == 2
rows = [json.loads(l) for l in open(f"{w}/ga.jsonl")]
assert sorted(r["relpath"] for r in rows) == [".github/workflows/ci.yml", "src/main.py"]
sql = open(f"{w}/ga.sql").read()
for leak in ("workflows", "main.py", "ci.yml", w):
    assert leak not in sql, leak
print("OK D3 labelled root: same asset ids from two clone locations, .git skipped by name, .github kept, no path in the SQL")
PY2
# D4 Drive export: metadata listing (no content), page duplicates folded, digest kind recorded, no title in the SQL.
python3 -I estate/collectors/drive_listing.py --roots estate/tests/fixture_drive/roots.json \
  --files estate/tests/fixture_drive/files.jsonl --out "$W/listing.jsonl" >/dev/null
python3 -I estate/collectors/disk_index.py --listing "$W/listing.jsonl" --scope generation:drive \
  --index "$W/d.jsonl" --sql "$W/d.sql" --manifest "$W/dm.json" >/dev/null
python3 - "$W" <<'PY2'
import json, sys
w = sys.argv[1]
m = json.load(open(f"{w}/dm.json"))
assert m["files"] == 5 and m["digest_kinds"] == {"md5": 1, "metadata": 3, "sha256": 1}, m
assert m["by_root_label"]["drive:V9"] == {"files": 4, "bytes": 4240, "unknown_size": 1}, m
rel = sorted(json.loads(l)["relpath"] for l in open(f"{w}/listing.jsonl"))
assert rel == ["Synthetic-folder/plan-alpha.md", "Synthetic-folder/plan-alpha.md [D2]", "blob-delta.bin", "link-gamma", "spec-beta"], rel
sql = open(f"{w}/d.sql").read()
for leak in ("Synthetic-folder", "plan-alpha", "spec-beta", "link-gamma", "blob-delta", "ROOT9", "D2"):
    assert leak not in sql, leak
print("OK D4 Drive listing: 5 files, duplicates folded, same-title files kept apart, digest kinds counted, no title in the SQL")
PY2
for i in 1 2; do
  $PSQL -v ON_ERROR_STOP=1 -q -d $DB -c "SET ROLE aspace_v6_writer" -f "$W/ga.sql" >/dev/null
  $PSQL -v ON_ERROR_STOP=1 -q -d $DB -c "SET ROLE aspace_v6_writer" -f "$W/d.sql" >/dev/null
done
test "$($PSQL -At -d $DB -c "SELECT count(*) FROM aspace_v6.asset WHERE scope='generation:V9:github'")" = 2
test "$($PSQL -At -d $DB -c "SELECT count(*) FROM aspace_v6.asset WHERE scope='generation:drive'")" = 5
test "$($PSQL -At -d $DB -c "SELECT count(*) FROM aspace_v6.coverage WHERE status='partial'")" = 3
echo "OK D5 labelled clone and Drive listing applied twice by the writer role, no duplicate"
echo "W04-M01 rehearsal OK"
