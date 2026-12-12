import { createClient } from "npm:@supabase/supabase-js@2.98.0";

function liveSignals(project: string, key: string, request: Request) {
  const client = createClient(project, key, { auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false } });
  const bytes = new TextEncoder();
  const channel = client.channel("v6:madinat:read", { config: { private: true } });
  let closed = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cleanup = () => {};
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      const emit = (event: string, data: unknown) => {
        if (!closed) controller.enqueue(bytes.encode("event: " + event + "\ndata: " + JSON.stringify(data) + "\n\n"));
      };
      cleanup = () => {
        if (closed) return;
        closed = true;
        if (timer !== undefined) clearTimeout(timer);
        request.signal.removeEventListener("abort", cleanup);
        void client.removeChannel(channel).catch(() => {});
        try { controller.close(); } catch { /* already cancelled */ }
      };
      if (request.signal.aborted) { cleanup(); return; }
      request.signal.addEventListener("abort", cleanup, { once: true });
      timer = setTimeout(cleanup, 25000);
      void (async () => {
        try {
          await client.realtime.setAuth(key);
          if (closed) return;
          channel.on("broadcast", { event: "workgraph_changed" }, (message) => {
            const sequence = message.payload?.sequence;
            if (typeof sequence === "string" && /^[1-9][0-9]{0,18}$/.test(sequence))
              emit("workgraph_changed", { sequence });
          }).subscribe(status => {
            if (status === "SUBSCRIBED") emit("subscription", { status: "connected" });
            else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") cleanup();
          });
        } catch { cleanup(); }
      })();
    },
    cancel() { cleanup(); },
  });
  return new Response(body, {
    status: 200,
    headers: { "content-type": "text/event-stream; charset=utf-8", "cache-control": "private, no-store", "x-accel-buffering": "no" },
  });
}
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
    if (new URL(req.url).pathname.endsWith("/events")) return liveSignals(project, service, req);
    return answer(200, snapshot);
  } catch {
    return answer(503, { error: "unavailable" });
  }
});
