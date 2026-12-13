#!/usr/bin/env bash
# W02-M03 rehearsal: knowledge, capability, authority and evidence graphs each hold at least one
# node kind and one relation, with provenance, applied twice as the writer role.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
DB="w02_$$"
$PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null' EXIT
$PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -f supabase/migrations/20261211222705_stap001_estate_foundation.sql >/dev/null
if [ $# -eq 0 ]; then set -- estate/ontology/graphs_w02_public.json estate/tests/fixture_knowledge.json; fi
python3 estate/ontology/graphs.py "$@" > /tmp/w02.sql
for i in 1 2; do $PSQL -v ON_ERROR_STOP=1 -q -d "$DB" -c "SET ROLE aspace_v6_writer" -f /tmp/w02.sql >/dev/null; done
for g in knowledge capability authority evidence; do
  N=$($PSQL -At -d "$DB" -c "SELECT count(*) FROM aspace_v6.graph_node n JOIN aspace_v6.asset_relation r ON r.from_id=n.asset_id JOIN aspace_v6.observation o ON o.asset_id=n.asset_id WHERE n.graph='$g' AND n.source_ref<>'' AND r.source_ref<>''")
  echo "$g nodes_with_relation_and_provenance=$N"; test "$N" -ge 1
done
echo "W02-M03 rehearsal OK"
# Graphes tirés de fichiers versionnés à un commit figé (dépôt synthétique en CI), provenance par SHA-256.
estate/tests/rehearse_graphs_sources.sh
