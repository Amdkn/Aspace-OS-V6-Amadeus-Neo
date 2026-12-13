#!/usr/bin/env bash
# W07-M02 rehearsal: control against treatment report, with a synthetic control arm.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
DB="w07m02_$$"; W=$(mktemp -d)
$PSQL -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$W"' EXIT
estate/benchmark/replay.sh "$DB"
python3 estate/benchmark/run.py estate/benchmark/questions.json "$PSQL -d $DB" > "$W/score.json"
python3 estate/benchmark/substitution.py estate/benchmark/questions.json "$W/score.json" \
  --control-answers estate/tests/fixture_control_answers.json > "$W/report.json"
python3 - "$W/report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
assert r["treatment"]["score"] == 1.0, r["treatment"]
assert r["agreement"] == {"both": 7, "treatment_only": 17, "control_only": 0, "neither": 0}, r["agreement"]
assert r["gap_points"] == 70.8, r["gap_points"]
assert r["gain_source"]["share_on_estate_facts"] == 1.0
print("OK S1 gap", r["gap_points"], "points, gain from estate facts", r["gain_source"]["share_on_estate_facts"])
PY
if python3 estate/benchmark/substitution.py estate/benchmark/questions.json "$W/score.json" >/dev/null 2>&1; then
  echo "control ran without answers or model"; exit 1; fi
echo "OK S2 no report without a control arm"
echo "W07-M02 rehearsal OK"
