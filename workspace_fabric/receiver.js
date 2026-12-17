function validateBatch(batch, authorizedScope, sha256, canonical) {
  const fail=reason=>{throw Error(reason)};
  const isText=x=>typeof x==="string"&&x.length>0;
  const keys=(obj,list)=>obj&&typeof obj==="object"&&!Array.isArray(obj)&&Object.keys(obj).sort().join(",")===list.slice().sort().join(",");
  if (!keys(batch,["schema","scope","cursor","next","terminal","events","digest","excluded"])||batch.schema!=="aspace.workspace.batch.v1") fail("BATCH_SHAPE");
  if (!isText(authorizedScope)||batch.scope!==authorizedScope) fail("SCOPE_DENIED");
  if (![batch.cursor,batch.next].every(x=>isText(x)&&x.length<=8192)||typeof batch.terminal!=="boolean"||!Number.isSafeInteger(batch.excluded)||batch.excluded<0||!Array.isArray(batch.events)||batch.events.length>100) fail("BATCH_FIELDS");
  if(batch.cursor===batch.next&&(!batch.terminal||batch.events.length))fail("CURSOR_INVALID");
  const source="urn:aspace:workspace:drive:"+encodeURIComponent(authorizedScope);
  const seen=new Set();
  for(const e of batch.events){
    if(!keys(e,["specversion","source","id","datacontenttype","type","time","subject","data"])||e.specversion!=="1.0"||e.source!==source||e.datacontenttype!=="application/json"||!isText(e.subject)||!isText(e.time)||!Number.isFinite(Date.parse(e.time)))fail("EVENT_SHAPE");
    const d=e.data;
    if(!d||d.native_id!==e.subject||d.author_status!=="unknown")fail("EVENT_DATA");
    if(e.type==="aspace.workspace.asset.observed.v1"){
      if(!keys(d,["native_id","observation","version","mime_type","name","trashed","author_status"])||d.observation!=="observed"||typeof d.version!=="string"||!/^[0-9]+$/.test(d.version)||!isText(d.mime_type)||!isText(d.name)||typeof d.trashed!=="boolean")fail("EVENT_DATA");
    }else if(e.type==="aspace.workspace.asset.unavailable.v1"){
      if(!keys(d,["native_id","observation","author_status"])||d.observation!=="access_lost_or_removed")fail("EVENT_DATA");
    }else fail("EVENT_TYPE");
    const material={type:e.type,time:e.time,subject:e.subject,data:d};
    if(e.id!==sha256(canonical(material))||seen.has(e.id))fail("EVENT_ID");
    seen.add(e.id);
  }
  if(batch.events.some((e,i)=>i>0&&batch.events[i-1].id>=e.id))fail("EVENT_ORDER");
  const material={schema:batch.schema,scope:batch.scope,cursor:batch.cursor,next:batch.next,terminal:batch.terminal,events:batch.events};
  const wire=canonical(material);
  if(wire.length>1000000||batch.digest!==sha256(wire))fail("BATCH_DIGEST");
  return {wire,digest:batch.digest,scope:authorizedScope};
}

function receiveBatch(batch,authority,io) {
  if(!authority||typeof authority.scope!=="string"||typeof authority.allows!=="function")throw Error("AUTH_REQUIRED");
  const checked=validateBatch(batch,authority.scope,io.sha256,io.canonical);
  // Membership is resolved from an authorized baseline and current ancestry, not client claims.
  if(batch.events.some(e=>authority.allows(e)!==true))throw Error("ASSET_SCOPE_DENIED");
  // atomicCommit must return only after transaction COMMIT; no acknowledgement on ambiguity.
  return io.atomicCommit(checked);
}
module.exports={validateBatch,receiveBatch};
