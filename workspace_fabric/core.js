/* WF01 candidate: pure deterministic core; no network or production authority. SHA-256 injected by adapter. */
function canonical(v) {
  if (v === null || typeof v === "boolean" || typeof v === "string") return JSON.stringify(v);
  if (typeof v === "number" && Number.isFinite(v)) return JSON.stringify(v);
  if (Array.isArray(v)) return "[" + v.map(canonical).join(",") + "]";
  if (v && typeof v === "object" && Object.getPrototypeOf(v) === Object.prototype)
    return "{" + Object.keys(v).sort().map(k => JSON.stringify(k)+":"+canonical(v[k])).join(",") + "}";
  throw Error("NON_JSON_VALUE");
}

function required(v, name) {
  if (typeof v !== "string" || !v.trim()) throw Error("INVALID_"+name);
  return v;
}

function planPage(page, cursor, scope, classify, sha256) {
  required(cursor,"CURSOR"); required(scope,"SCOPE");
  const next=required(page.nextPageToken || page.newStartPageToken,"NEXT_CURSOR");
  if ((!!page.nextPageToken === !!page.newStartPageToken) || (next === cursor && (page.nextPageToken || !Array.isArray(page.changes) || page.changes.length))) throw Error("AMBIGUOUS_CURSOR");
  if (!Array.isArray(page.changes)) throw Error("INVALID_CHANGES");
  const source="urn:aspace:workspace:drive:"+encodeURIComponent(scope);
  const byId=new Map(); let excluded=0;
  for (const change of page.changes) {
    const membership=classify(change);
    if (membership === "outside") { excluded++; continue; }
    if (membership !== "inside") throw Error("SCOPE_UNRESOLVED");
    const id=required(change.fileId,"FILE_ID");
    const time=required(change.time,"TIME");
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(time)||!Number.isFinite(Date.parse(time))) throw Error("INVALID_TIME");
    const removed=change.removed === true;
    let data;
    if (removed) data={native_id:id,observation:"access_lost_or_removed",author_status:"unknown"};
    else {
      const f=change.file;
      if (!f || f.id!==id) throw Error("INVALID_FILE");
      data={native_id:id,observation:"observed",version:required(f.version,"VERSION"),mime_type:required(f.mimeType,"MIME"),name:required(f.name,"NAME"),trashed:f.trashed===true,author_status:"unknown"};
    }
    const material={type:removed?"aspace.workspace.asset.unavailable.v1":"aspace.workspace.asset.observed.v1",time,subject:id,data};
    const event={specversion:"1.0",source,id:sha256(canonical(material)),datacontenttype:"application/json",...material};
    byId.set(event.id,event);
  }
  const events=[...byId.values()].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
  const material={schema:"aspace.workspace.batch.v1",scope,cursor,next,terminal:!page.nextPageToken,events};
  return {...material,digest:sha256(canonical(material)),excluded};
}

function runPage(io,scope) {
  return io.lock(()=>{
    const cursor=io.cursor();
    const batch=planPage(io.read(cursor),cursor,scope,io.classify,io.sha256);
    const ack=io.commit(batch);
    if (!ack || ack.durable!==true || ack.digest!==batch.digest || ack.scope!==scope || ack.cursor!==cursor || ack.next!==batch.next || ack.accepted!==batch.events.length) throw Error("ACK_MISMATCH");
    // compare-and-set protects against stale execution; receiver must deduplicate event (source,id).
    if (io.advance(cursor,batch.next)!==true) throw Error("CURSOR_CONFLICT");
    return {events:batch.events.length,excluded:batch.excluded,terminal:batch.terminal,digest:batch.digest};
  });
}

function validateHeaders(actual,expected) {
  if (!Array.isArray(actual)||!Array.isArray(expected)||actual.length!==expected.length||new Set(expected).size!==expected.length||expected.some((x,i)=>typeof x!=="string"||!x||actual[i]!==x)) throw Error("PROJECTION_SCHEMA_DRIFT");
  return true;
}
if(typeof module!=='undefined')module.exports={canonical,planPage,runPage,validateHeaders};
