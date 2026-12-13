#!/usr/bin/env bash
# W06-M02 rehearsal: a passport goes L0 -> L2 only through a trial replayed twice with the same digest.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
DB="w06m02_$$"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -f /tmp/w06m02_$$*.sql' EXIT
D="$PSQL -X -v ON_ERROR_STOP=1 -q -d $DB"
$D -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
$D -f supabase/migrations/20261213020000_stap_s0_level_transition.sql >/dev/null
python3 estate/stap/passports.py estate/stap/candidates_w06.json > /tmp/w06m02_$$.sql
$D -c "SET ROLE aspace_v6_writer" -f /tmp/w06m02_$$.sql >/dev/null
ASSET=$($PSQL -At -d $DB -c "SELECT asset_id FROM aspace_v6.stap_passport ORDER BY asset_id LIMIT 1")
REV=$(printf '%040d' 7 | tr 0 a)
fails() { if "$@" >/dev/null 2>&1; then echo "expected refusal: $*"; exit 1; fi; }

# 1. Direct writes are refused: no level above L1 at creation, no level change outside the promotion function.
fails $D -c "UPDATE aspace_v6.stap_passport SET current_level=2 WHERE asset_id='$ASSET'"
fails $D -c "SELECT public.v6_promote_passport('$ASSET', 2::smallint)"
echo "OK P1 no promotion without a reproducible trial"

# 2. A non-deterministic trial produces no transition.
if python3 estate/stap/trial.py --asset "$ASSET" --from 0 --to 2 --revision "$REV" --batch synthetic-batch \
     --evidence-url https://example.org/run/1 -- python3 -c 'import os,random;open(os.environ["OUT"]+"/r","w").write(str(random.random()))' \
     > /tmp/w06m02_$$_bad.sql 2>/dev/null; then echo "non-deterministic trial accepted"; exit 1; fi
test ! -s /tmp/w06m02_$$_bad.sql
echo "OK P2 non-reproducible trial rejected"

# 3. A deterministic trial on a synthetic authorised batch gives a transition; promotion then succeeds once.
python3 estate/stap/trial.py --asset "$ASSET" --from 0 --to 2 --revision "$REV" --batch synthetic-batch \
  --evidence-url https://example.org/run/2 -- python3 -c 'import os,hashlib;open(os.environ["OUT"]+"/frames.txt","w").write("\n".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(100)))' \
  > /tmp/w06m02_$$_ok.sql 2>/tmp/w06m02_$$_report.json
$D -c "SET ROLE aspace_v6_writer" -f /tmp/w06m02_$$_ok.sql
$D -c "SELECT public.v6_promote_passport('$ASSET', 2::smallint)" >/dev/null
test "$($PSQL -At -d $DB -c "SELECT current_level||':'||revision FROM aspace_v6.stap_passport WHERE asset_id='$ASSET'")" = "2:$REV"
echo "OK P3 L0 -> L2 with revision pinned"

# 4. No second promotion beyond the target, and the writer role cannot promote.
fails $D -c "SELECT public.v6_promote_passport('$ASSET', 3::smallint)"
fails $D -c "SET ROLE aspace_v6_writer; SELECT public.v6_promote_passport('$ASSET', 2::smallint)"
fails $D -c "SET ROLE aspace_v6_writer; INSERT INTO aspace_v6.stap_passport(asset_id,current_level,target_level,upstream_url,mode) SELECT id,2,2,'https://x','EXTRACT' FROM aspace_v6.asset WHERE id NOT IN (SELECT asset_id FROM aspace_v6.stap_passport) LIMIT 1"
echo "OK P4 target and roles enforced"
echo "W06-M02 rehearsal OK"
