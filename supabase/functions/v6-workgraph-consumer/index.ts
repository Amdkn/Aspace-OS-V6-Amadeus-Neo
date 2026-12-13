// W09-M01 : consommateur de la file v6_missions.
// POST seulement, protégé par un secret partagé gardé dans Vault (v6_consumer_secret) envoyé par pg_cron via pg_net.
// Le travail est fait en base par public.v6_workgraph_consume (consommation unique, reprise, journal).
import { createClient } from "npm:@supabase/supabase-js@2.98.0";

function sameSecret(a: string, b: string): boolean {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  if (x.length !== y.length || x.length < 32) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

// Le secret attendu vit dans Vault (v6_consumer_secret) ; s'il est aussi posé en variable V6_CONSUMER_SECRET, on compare localement.
async function authorized(given: string, url: string, key: string): Promise<boolean> {
  const local = Deno.env.get("V6_CONSUMER_SECRET");
  if (local) return sameSecret(given, local);
  if (given.length < 32) return false;
  const client = createClient(url, key, { auth: { autoRefreshToken: false, persistSession: false } });
  const { data, error } = await client.rpc("v6_shared_secret_ok", { p_name: "v6_consumer_secret", p_given: given });
  return !error && data === true;
}

Deno.serve(async (request: Request) => {
  if (request.method !== "POST") return new Response(null, { status: 405, headers: { Allow: "POST" } });
  const project = Deno.env.get("SUPABASE_URL");
  const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!project || !key) return new Response(null, { status: 503 });
  const given = request.headers.get("x-v6-consumer-secret") ?? "";
  if (!(await authorized(given, project, key))) return new Response(null, { status: 401 });
  const client = createClient(project, key, { auth: { autoRefreshToken: false, persistSession: false } });
  const { data, error } = await client.rpc("v6_workgraph_consume", { batch: 32, caller: "edge_function" });
  if (error) return Response.json({ error: "consume_failed" }, { status: 502 });
  return Response.json(data, { status: data?.error ? 500 : 200 });
});
