#!/usr/bin/env bash
# W02-M03 : répétition de estate/ontology/graphs_sources.py.
# Rejoue toutes les migrations dans l'ordre, applique le SQL deux fois en rôle aspace_v6_writer (idempotence :
# mêmes comptes après le second passage), puis estate/tests/graphs_sources_test.sql, qui doit afficher
# « OK W02-M03-GRAPHS ».
# Sans argument : base jetable créée puis supprimée, SQL tiré du dépôt synthétique estate/tests/fixture_graphs.
# Avec un nom de base : cette base, déjà créée et vide, est utilisée et conservée.
# W02_SQL=chemin.sql : applique ce SQL (par exemple celui du registre privé) au lieu du dépôt synthétique.
set -euo pipefail
PSQL="${PSQL:-psql -h /tmp -p 55432 -U postgres}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
if [ -n "${1:-}" ]; then
  DB="$1"; trap 'rm -rf "$WORK"' EXIT
else
  DB="w02s_$$"
  $PSQL -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB"
  trap '$PSQL -qc "DROP DATABASE IF EXISTS $DB" >/dev/null; rm -rf "$WORK"' EXIT
fi
run() { $PSQL -X -v ON_ERROR_STOP=1 -q -d "$DB" "$@"; }
# Rôles que Supabase fournit ; les migrations leur retirent ou leur donnent des droits s'ils existent.
for r in anon authenticated service_role; do
  run -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='$r') THEN CREATE ROLE $r; END IF; END \$\$" >/dev/null
done
for m in $(ls "$ROOT"/supabase/migrations/*.sql | sort); do run -f "$m" >/dev/null; done

SQL="${W02_SQL:-}"
if [ -z "$SQL" ]; then
  cp -R "$ROOT/estate/tests/fixture_graphs" "$WORK/repo"
  export GIT_AUTHOR_DATE=2026-01-02T00:00:00Z GIT_COMMITTER_DATE=2026-01-02T00:00:00Z
  git -C "$WORK/repo" init -q
  git -C "$WORK/repo" add -A
  git -C "$WORK/repo" -c user.name=fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false \
    commit -qm "V6-W02-M03 commit synthétique de la fixture"
  SQL="$WORK/graphs.sql"
  python3 -I "$ROOT/estate/ontology/graphs_sources.py" --repo "$WORK/repo" --commit HEAD \
    --slug fixture/graphs --repo-id 99 --out "$SQL"
fi

COUNT="SELECT (SELECT count(*) FROM aspace_v6.asset)||'/'||(SELECT count(*) FROM aspace_v6.observation)||'/'||(SELECT count(*) FROM aspace_v6.graph_node)||'/'||(SELECT count(*) FROM aspace_v6.asset_relation)||'/'||(SELECT count(*) FROM aspace_v6.coverage)"
run -c "SET ROLE aspace_v6_writer" -f "$SQL" >/dev/null
FIRST=$(run -At -c "$COUNT")
run -c "SET ROLE aspace_v6_writer" -f "$SQL" >/dev/null
SECOND=$(run -At -c "$COUNT")
echo "asset/observation/graph_node/asset_relation/coverage after pass 1=$FIRST pass 2=$SECOND"
test "$FIRST" = "$SECOND"
run -f "$ROOT/estate/tests/graphs_sources_test.sql" | tee "$WORK/test.log"
grep -q "^OK W02-M03-GRAPHS$" "$WORK/test.log"
