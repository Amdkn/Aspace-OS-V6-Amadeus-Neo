// REMPLACÉE PAR L'ADR 0004 : la synchro passe par le workflow workgraph-issues-mirror (issues et règles du projet n° 14)
// et par le tirage GitHub sans jeton (supabase/workgraph/github_pull.sql, ADR 0003). Gardée pour l'historique ; ne pas déployer.
// W01-M03 : synchro dans les deux sens entre le Projet GitHub "V6 — Sovereign WorkGraph" et aspace_v6.mission.
// POST seulement, protégé par un secret partagé gardé dans Vault (v6_project_sync_secret) envoyé par pg_cron via pg_net chaque minute.
// 1. lit toutes les cartes du projet (champ texte "Mission ID", champ "Status") ;
// 2. appelle public.v6_project_sync_plan, qui tire en base ce qui a changé côté projet (règles de mission_state comprises) ;
// 3. applique dans le projet les poussées et créations du plan ;
// 4. accuse réception de ce qui a réussi (public.v6_project_sync_ack), pour que la base commune avance.
// {"dry_run": true} lit le projet et rend les cartes vues, sans rien écrire nulle part.
import { createClient } from "npm:@supabase/supabase-js@2.98.0";

const STATES = ["capture", "ready", "running", "review", "done", "blocked"] as const;
type State = typeof STATES[number];
type Item = { item_id: string; mission_id: string | null; state: State | null };
type Action = { action: string; item_id?: string; mission_id: string; state?: State; title?: string };

function sameSecret(a: string, b: string): boolean {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  if (x.length !== y.length || x.length < 32) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

async function github(token: string, query: string, variables: Record<string, unknown>) {
  const response = await fetch("https://api.github.com/graphql", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", "User-Agent": "aspace-v6-project-sync" },
    body: JSON.stringify({ query, variables }),
  });
  const body = await response.json();
  if (!response.ok || body.errors) throw new Error(`github ${response.status} ${JSON.stringify(body.errors ?? "").slice(0, 300)}`);
  return body.data;
}

const READ = `query($owner:String!,$number:Int!,$after:String){
  user(login:$owner){ projectV2(number:$number){
    id
    fields(first:50){ nodes{
      ... on ProjectV2Field{ id name }
      ... on ProjectV2SingleSelectField{ id name options{ id name } } } }
    items(first:100, after:$after){ pageInfo{ hasNextPage endCursor } nodes{
      id
      fieldValues(first:30){ nodes{
        ... on ProjectV2ItemFieldTextValue{ text field{ ... on ProjectV2FieldCommon{ name } } }
        ... on ProjectV2ItemFieldSingleSelectValue{ name field{ ... on ProjectV2FieldCommon{ name } } } } } } } } } }`;

const SET_STATUS = `mutation($project:ID!,$item:ID!,$field:ID!,$option:String!){
  updateProjectV2ItemFieldValue(input:{projectId:$project,itemId:$item,fieldId:$field,value:{singleSelectOptionId:$option}}){ projectV2Item{ id } } }`;
const SET_TEXT = `mutation($project:ID!,$item:ID!,$field:ID!,$text:String!){
  updateProjectV2ItemFieldValue(input:{projectId:$project,itemId:$item,fieldId:$field,value:{text:$text}}){ projectV2Item{ id } } }`;
const ADD_DRAFT = `mutation($project:ID!,$title:String!){
  addProjectV2DraftIssue(input:{projectId:$project,title:$title}){ projectItem{ id } } }`;

// Le secret attendu vit dans Vault (v6_project_sync_secret) ; s'il est aussi posé en variable V6_PROJECT_SYNC_SECRET, on compare localement.
async function authorized(given: string, url: string, key: string): Promise<boolean> {
  const local = Deno.env.get("V6_PROJECT_SYNC_SECRET");
  if (local) return sameSecret(given, local);
  if (given.length < 32) return false;
  const client = createClient(url, key, { auth: { autoRefreshToken: false, persistSession: false } });
  const { data, error } = await client.rpc("v6_shared_secret_ok", { p_name: "v6_project_sync_secret", p_given: given });
  return !error && data === true;
}

Deno.serve(async (request: Request) => {
  if (request.method !== "POST") return new Response(null, { status: 405, headers: { Allow: "POST" } });
  const url = Deno.env.get("SUPABASE_URL"), key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !key) return new Response(null, { status: 503 });
  if (!(await authorized(request.headers.get("x-v6-project-sync-secret") ?? "", url, key))) {
    return new Response(null, { status: 401 });
  }
  const token = Deno.env.get("V6_GITHUB_PROJECT_TOKEN");
  const owner = Deno.env.get("V6_PROJECT_OWNER") ?? "Amdkn";
  const number = Number(Deno.env.get("V6_PROJECT_NUMBER") ?? "14");
  if (!token) return new Response(null, { status: 503 });
  const dryRun = (await request.json().catch(() => ({})))?.dry_run === true;

  // 1. Lecture complète du projet.
  let projectId = "", statusField: { id: string; options: { id: string; name: string }[] } | null = null, missionField = "";
  const items: Item[] = [];
  let after: string | null = null;
  do {
    const data = await github(token, READ, { owner, number, after });
    const project = data.user.projectV2;
    projectId = project.id;
    for (const field of project.fields.nodes) {
      if (field?.name === "Status" && field.options) statusField = field;
      if (field?.name === "Mission ID") missionField = field.id;
    }
    for (const node of project.items.nodes) {
      let mission: string | null = null, label: string | null = null;
      for (const value of node.fieldValues.nodes) {
        if (value?.field?.name === "Mission ID" && typeof value.text === "string") mission = value.text.trim();
        if (value?.field?.name === "Status" && typeof value.name === "string") label = value.name.trim().toLowerCase();
      }
      const state = STATES.find((s) => s === label) ?? null;
      items.push({ item_id: node.id, mission_id: mission, state });
    }
    after = project.items.pageInfo.hasNextPage ? project.items.pageInfo.endCursor : null;
  } while (after);
  if (!statusField || !missionField) return Response.json({ error: "champs Status ou Mission ID absents du projet" }, { status: 422 });
  const optionFor = (state: State) => statusField!.options.find((o) => o.name.trim().toLowerCase() === state)?.id;
  const missing = STATES.filter((s) => !optionFor(s));
  if (dryRun) return Response.json({ items, missing_status_options: missing });

  // 2. Plan en base (les tirages y sont déjà faits).
  const db = createClient(url, key, { auth: { autoRefreshToken: false, persistSession: false } });
  const { data: plan, error } = await db.rpc("v6_project_sync_plan", { items });
  if (error) return Response.json({ error: "plan_failed" }, { status: 502 });

  // 3. Poussées et créations.
  const acks: { mission_id: string; item_id: string; state: State }[] = [];
  const failures: { mission_id: string; error: string }[] = [];
  for (const action of plan.actions as Action[]) {
    if (action.action !== "push" && action.action !== "create") continue;
    const option = optionFor(action.state!);
    if (!option) { failures.push({ mission_id: action.mission_id, error: `option Status absente : ${action.state}` }); continue; }
    try {
      let item = action.item_id;
      if (action.action === "create") {
        item = (await github(token, ADD_DRAFT, { project: projectId, title: action.title })).addProjectV2DraftIssue.projectItem.id;
        await github(token, SET_TEXT, { project: projectId, item, field: missionField, text: action.mission_id });
      }
      await github(token, SET_STATUS, { project: projectId, item, field: statusField.id, option });
      acks.push({ mission_id: action.mission_id, item_id: item!, state: action.state! });
    } catch (e) {
      failures.push({ mission_id: action.mission_id, error: String(e).slice(0, 200) });
    }
  }

  // 4. Accusé de réception de ce qui a réussi ; le reste sera repris au passage suivant.
  const { error: ackError } = await db.rpc("v6_project_sync_ack", { run: plan.run, acks });
  if (ackError) return Response.json({ error: "ack_failed", run: plan.run }, { status: 502 });
  return Response.json({ run: plan.run, items: items.length, applied: acks.length, failures, missing_status_options: missing },
    { status: failures.length ? 207 : 200 });
});
