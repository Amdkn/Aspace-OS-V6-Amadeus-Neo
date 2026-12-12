// Server-to-server only. This function never returns an authorization token or mission rows.
const noCache = { "cache-control": "private, no-store", "content-type": "application/json" };
const answer = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: noCache });

Deno.serve(async req => {
  if (req.method !== "GET") return answer(405, { error: "read_only" });
  const auth = req.headers.get("authorization") ?? "";
  if (!/^Bearer [a-f0-9]{64}$/.test(auth)) return answer(401, { error: "unauthorized" });
  const project = Deno.env.get("SUPABASE_URL");
  const service = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!project || !service) return answer(503, { error: "unavailable" });
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(auth.slice(7))));
  const tokenDigest = Array.from(digest, b => b.toString(16).padStart(2, "0")).join("");
  try {
    const res = await fetch(new URL("/rest/v1/rpc/v6_madinat_projection_read", project), {
      method: "POST", redirect: "error", signal: AbortSignal.timeout(3500),
      headers: { authorization: "Bearer " + service, apikey: service, "content-type": "application/json" },
      body: JSON.stringify({ token_digest: tokenDigest }),
    });
    if (!res.ok) return answer(503, { error: "unavailable" });
    const snapshot = await res.json();
    if (!snapshot) return answer(401, { error: "unauthorized" });
    return answer(200, snapshot);
  } catch {
    return answer(503, { error: "unavailable" });
  }
});
