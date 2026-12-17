/* Apps Script V8 adapter. Inject existing authorized scope and durable receiver; does not install triggers or initialize cursors. */
function makeAppsScriptIo(scope, services, classify, commit) {
  if (typeof scope!=="string" || !/^[A-Za-z0-9_-]{10,200}$/.test(scope)) throw Error("INVALID_ROOT");
  if (typeof classify!=="function" || typeof commit!=="function") throw Error("MISSING_AUTHORIZED_ADAPTER");
  const {Drive,LockService,PropertiesService,Utilities}=services;
  const props=PropertiesService.getScriptProperties(), key="WF01_CURSOR_"+scope;
  return {
    lock(fn){const lock=LockService.getScriptLock(); if(!lock.tryLock(1000)) throw Error("BUSY");try{return fn();}finally{lock.releaseLock();}},
    cursor(){const c=props.getProperty(key);if(!c)throw Error("BASELINE_REQUIRED");return c;},
    read(cursor){const p=Drive.Changes.list(cursor,{spaces:"drive",includeRemoved:true,pageSize:100,fields:"nextPageToken,newStartPageToken,changes(fileId,time,removed,changeType,file(id,name,mimeType,version,trashed,parents))"});return {...p,changes:p.changes||[]};},
    classify,commit,
    sha256(s){return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,s,Utilities.Charset.UTF_8).map(b=>(b&255).toString(16).padStart(2,"0")).join("");},
    advance(old,next){if(props.getProperty(key)!==old)return false;props.setProperty(key,next);return true;}
  };
}
if(typeof module!=='undefined')module.exports={makeAppsScriptIo};
