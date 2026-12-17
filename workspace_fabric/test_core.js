const api=require('./core.js');
const {createHash}=require('node:crypto');
function tests(api, hash) {
  const {canonical,planPage,runPage,validateHeaders}=api;
  let count=0;
  function check(ok,label){if(!ok)throw Error("FAIL "+label);count++;}
  function rejects(fn,reason){try{fn();}catch(e){check(e.message===reason,reason);return;}throw Error("EXPECTED "+reason);}
  const c={fileId:"a",time:"2026-12-17T15:00:00Z",file:{id:"a",version:"123",name:"Business v11",mimeType:"application/vnd.google-apps.document"}};
  const p={changes:[c],newStartPageToken:"t2"};
  const plan=(page=p,cls=()=> "inside")=>planPage(page,"t1","V6",cls,hash);
  check(canonical({b:2,a:1})===canonical({a:1,b:2}),"canonical");
  check(plan().digest===plan().digest,"stable digest");
  check(plan().events[0].data.author_status==="unknown","no invented author");
  check(plan({...p,changes:[c,c]}).events.length===1,"dedup");
  check(plan(p,()=> "outside").events.length===0,"scope exclusion");
  rejects(()=>plan(p,()=> "unknown"),"SCOPE_UNRESOLVED");
  check(plan({...p,changes:[{fileId:"a",time:c.time,removed:true}]}).events[0].data.observation==="access_lost_or_removed","no invented deletion");
  rejects(()=>plan({...p,changes:[{...c,file:{...c.file,id:"x"}}]}),"INVALID_FILE");
  rejects(()=>plan({...p,newStartPageToken:"t1"}),"AMBIGUOUS_CURSOR");
  rejects(()=>plan({...p,nextPageToken:"t3"}),"AMBIGUOUS_CURSOR");
  check(plan({changes:[],newStartPageToken:"t1"}).terminal===true,"idle terminal");
  check(plan({changes:[c],nextPageToken:"t3"}).terminal===false,"pagination");
  rejects(()=>plan({...p,changes:[{...c,file:{...c.file,version:123}}]}),"INVALID_VERSION");
  let cursor="t1", durable=new Map(), fail=true, writes=0;
  const io={lock:f=>f(),cursor:()=>cursor,read:()=>p,classify:()=> "inside",sha256:hash,
    commit:b=>{for(const e of b.events)durable.set(e.source+":"+e.id,e);return {durable:true,digest:b.digest,scope:b.scope,cursor:b.cursor,next:b.next,accepted:b.events.length};},
    advance:(old,next)=>{if(fail)throw Error("INTERRUPTED");if(cursor!==old)return false;cursor=next;writes++;return true;}};
  rejects(()=>runPage(io,"V6"),"INTERRUPTED");check(cursor==="t1"&&durable.size===1,"commit before checkpoint");
  fail=false;check(runPage(io,"V6").terminal===true,"terminal result");check(cursor==="t2"&&durable.size===1&&writes===1,"replay");
  cursor="t1";const commit=io.commit;io.commit=()=>({durable:true});rejects(()=>runPage(io,"V6"),"ACK_MISMATCH");check(cursor==="t1","no cursor advance");
  io.commit=commit;io.advance=()=>false;rejects(()=>runPage(io,"V6"),"CURSOR_CONFLICT");
  check(validateHeaders(["asset_id","revision"],["asset_id","revision"]),"headers");
  rejects(()=>validateHeaders(["revision","asset_id"],["asset_id","revision"]),"PROJECTION_SCHEMA_DRIFT");
  return count;
}
console.log('WF01 assertions:',tests(api,s=>createHash('sha256').update(s).digest('hex')));
