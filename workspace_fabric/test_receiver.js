const api=require('./receiver.js');
const {canonical}=require('./core.js');
const {createHash}=require('node:crypto');
function receiverTests(api,hash,canon){
  const {validateBatch,receiveBatch}=api;
  let n=0;const ok=(v)=>{if(!v)throw Error("ASSERT");n++};
  function rejects(f,msg){try{f()}catch(e){ok(e.message===msg);return}throw Error("expected "+msg)}
  const scope="fixture-root";
  const data={native_id:"a",observation:"observed",version:"9007199254740993",mime_type:"text/plain",name:"Fixture",trashed:false,author_status:"unknown"};
  const m={type:"aspace.workspace.asset.observed.v1",time:"2026-12-17T15:00:00Z",subject:"a",data};
  const e={specversion:"1.0",source:"urn:aspace:workspace:drive:"+scope,id:hash(canon(m)),datacontenttype:"application/json",...m};
  const material={schema:"aspace.workspace.batch.v1",scope,cursor:"t1",next:"t2",terminal:true,events:[e]};
  const b={...material,digest:hash(canon(material)),excluded:0};
  const v=x=>validateBatch(x,scope,hash,canon);
  ok(v(b).digest===b.digest);
  rejects(()=>v({...b,scope:"outside"}),"SCOPE_DENIED");
  rejects(()=>v({...b,digest:"tampered"}),"BATCH_DIGEST");
  rejects(()=>v({...b,events:[{...e,id:"tampered"}]}),"EVENT_ID");
  rejects(()=>v({...b,events:[e,e]}),"EVENT_ID");
  rejects(()=>v({...b,events:[{...e,source:"outside"}]}),"EVENT_SHAPE");
  rejects(()=>v({...b,events:[{...e,data:{...data,author_status:"human"}}]}),"EVENT_DATA");
  rejects(()=>v({...b,events:[{...e,data:{...data,version:123}}]}),"EVENT_DATA");
  rejects(()=>v({...b,next:"t1"}),"CURSOR_INVALID");
  let calls=0;const io={sha256:hash,canonical:canon,atomicCommit:x=>{calls++;return x}};
  rejects(()=>receiveBatch(b,null,io),"AUTH_REQUIRED");
  rejects(()=>receiveBatch(b,{scope,allows:()=>false},io),"ASSET_SCOPE_DENIED");
  ok(calls===0);
  ok(receiveBatch(b,{scope,allows:()=>true},io).digest===b.digest&&calls===1);
  return n;
}
console.log('WF02 receiver assertions:',receiverTests(api,s=>createHash('sha256').update(s).digest('hex'),canonical));
