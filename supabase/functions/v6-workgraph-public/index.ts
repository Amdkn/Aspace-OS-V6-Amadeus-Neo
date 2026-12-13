// W10-M02 (ADR 0004) : projection publique du WorkGraph, sans jeton.
// À déployer sans vérification de jeton (verify_jwt false) :
//   supabase functions deploy v6-workgraph-public --no-verify-jwt
// GET seulement. Rend en JSON la vue aspace_v6.workgraph_public_v1 (mission_id, title, state, updated_at)
// et des compteurs par état. Rien du patrimoine : la vue ne joint aucune autre table.
// La fonction lit avec la clé de service que la plateforme injecte (SUPABASE_SERVICE_ROLE_KEY).
// Cette clé n'est écrite nulle part et n'est jamais renvoyée.

const STATES = ["capture", "ready", "running", "review", "done", "blocked"] as const;
type State = typeof STATES[number];
type Row = { mission_id: string; title: string; state: State; updated_at: string };

// Lecture ouverte à tous les sites ; aucune écriture possible.
const cors = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, OPTIONS",
  "access-control-allow-headers": "accept, content-type",
  "access-control-max-age": "86400",
};
const answer = (status: number, body: unknown, cache: string) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { ...cors, "content-type": "application/json; charset=utf-8", "cache-control": cache },
  });
const unavailable = () => answer(503, { error: "unavailable" }, "no-store");

function isRow(x: unknown): x is Row {
  if (typeof x !== "object" || x === null) return false;
  const r = x as Record<string, unknown>;
  return typeof r.mission_id === "string" && /^V6-W(0[1-9]|10)-M[0-9]{2}$/.test(r.mission_id)
    && typeof r.title === "string"
    && typeof r.state === "string" && (STATES as readonly string[]).includes(r.state)
    && typeof r.updated_at === "string";
}

Deno.serve(async req => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (req.method !== "GET") return answer(405, { error: "read_only" }, "no-store");
  const project = Deno.env.get("SUPABASE_URL");
  const service = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!project || !service) return unavailable();
  try {
    const res = await fetch(new URL("/rest/v1/rpc/v6_workgraph_public_read", project), {
      method: "POST", redirect: "error", signal: AbortSignal.timeout(3500),
      headers: { authorization: "Bearer " + service, apikey: service, "content-type": "application/json" },
      body: "{}",
    });
    if (!res.ok) return unavailable();
    const rows: unknown = await res.json();
    if (!Array.isArray(rows) || !rows.every(isRow)) return unavailable();
    const counts: Record<State, number> = { capture: 0, ready: 0, running: 0, review: 0, done: 0, blocked: 0 };
    // On recopie champ par champ : une colonne ajoutée par erreur dans la base ne sort pas d'ici.
    const missions = rows.map(r => {
      counts[r.state] += 1;
      return { mission_id: r.mission_id, title: r.title, state: r.state, updated_at: r.updated_at };
    });
    return answer(200, {
      schema: "aspace.v6.workgraph-public.v1",
      observed_at: new Date().toISOString(),
      total: missions.length,
      counts,
      missions,
    }, "public, max-age=30");
  } catch {
    return unavailable();
  }
});
