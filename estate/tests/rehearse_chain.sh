#!/usr/bin/env bash
# W05-M03 rehearsal: a test batch goes through the chain; changing one model reprocesses only that stage and what follows.
set -euo pipefail
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
run() { python3 -I estate/chain/chain.py --batch estate/tests/fixture_chain --cache "$W/cache" --log "$W/log.jsonl" --config "$1"; }
stage() { python3 -c "import json,sys;r=json.loads(sys.argv[1]);print(','.join(f\"{s['processed']}/{s['reused']}\" for s in r['stages']))" "$1"; }
A=$(run estate/chain/chain_v1.json); test "$(stage "$A")" = "6/0,6/0,6/0"; echo "OK C1 first pass processes every item: $(stage "$A")"
B=$(run estate/chain/chain_v1.json); test "$(stage "$B")" = "0/6,0/6,0/6"
test "$(echo "$A" | python3 -c 'import json,sys;print(json.load(sys.stdin)["output_sha256"])')" = "$(echo "$B" | python3 -c 'import json,sys;print(json.load(sys.stdin)["output_sha256"])')"
echo "OK C2 same chain again reprocesses nothing and gives the same output"
C=$(run estate/chain/chain_v2.json); test "$(stage "$C")" = "0/6,6/0,6/0"; echo "OK C3 keyword model change keeps segment cache: $(stage "$C")"
D=$(run estate/chain/chain_v1.json); test "$(stage "$D")" = "0/6,0/6,0/6"; echo "OK C4 going back to the first model reuses its results"
test "$(wc -l < "$W/log.jsonl")" = 4
python3 -c "import json,sys;[json.loads(l)['stages'][0]['seconds'] for l in open(sys.argv[1])]" "$W/log.jsonl"
echo "OK C5 throughput logged for every run"
echo "W05-M03 rehearsal OK"
