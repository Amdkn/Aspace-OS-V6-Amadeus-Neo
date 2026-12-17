// Local acceptance canary, not a Supabase or Apps Script E2E test. Node >=22.13.
const {DatabaseSync}=require('node:sqlite');
const {spawnSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const {mkdtempSync,rmSync}=require('node:fs');
const {tmpdir}=require('node:os');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const {runPage}=require('./core.js');
const hash=s=>createHash('sha256').update(s).digest('hex');
function open(path) {
  const db=new DatabaseSync(path);
  db.exec("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; CREATE TABLE IF NOT EXISTS cursor_state (id INTEGER PRIMARY KEY, token TEXT NOT NULL); INSERT OR IGNORE INTO cursor_state VALUES(1,'t1'); CREATE TABLE IF NOT EXISTS events(source TEXT NOT NULL,id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source,id));");
  return db;
}
function worker(path, crash) {
  const db=open(path);
  const io={
    lock:f=>f(), // sequential canary, not a concurrency proof
    cursor:()=>db.prepare('SELECT token FROM cursor_state WHERE id=1').get().token,
    read:()=>({newStartPageToken:'t2',changes:[{fileId:'fixture-a',time:'2026-12-17T15:00:00Z',file:{id:'fixture-a',version:'123',mimeType:'application/vnd.google-apps.document',name:'Synthetic document'}}]}),
    classify:()=> 'inside',sha256:hash,
    commit:b=>{
      db.exec('BEGIN IMMEDIATE');
      try {
        for(const e of b.events) {
          const json=JSON.stringify(e);
          db.prepare('INSERT OR IGNORE INTO events VALUES(?,?,?)').run(e.source,e.id,json);
          assert.equal(db.prepare('SELECT payload FROM events WHERE source=? AND id=?').get(e.source,e.id).payload,json);
        }
        db.exec('COMMIT');
      }catch(e){db.exec('ROLLBACK');throw e;}
      return {durable:true,digest:b.digest,scope:b.scope,cursor:b.cursor,next:b.next,accepted:b.events.length};
    },
    advance:(old,next)=>{if(crash)process.exit(86);return db.prepare('UPDATE cursor_state SET token=? WHERE id=1 AND token=?').run(next,old).changes===1;}
  };
  try {runPage(io,'synthetic-root');} finally {db.close();}
}
if(process.argv[2]==='worker')worker(process.argv[3],process.argv[4]==='crash');
else {
  const dir=mkdtempSync(join(tmpdir(),'wf01-')),path=join(dir,'test.sqlite');
  const inspect=()=>{const db=open(path);try{return {token:db.prepare('SELECT token FROM cursor_state').get().token,events:db.prepare('SELECT COUNT(*) AS n FROM events').get().n};}finally{db.close();}};
  try {
    const crash=spawnSync(process.execPath,[__filename,'worker',path,'crash']);
    assert.equal(crash.status,86);
    assert.deepEqual(inspect(),{token:'t1',events:1});
    const restart=spawnSync(process.execPath,[__filename,'worker',path,'restart']);
    assert.equal(restart.status,0,restart.stderr.toString());
    assert.deepEqual(inspect(),{token:'t2',events:1});
    console.log('WF01 durable canary: 4/4; forced exit 86; one committed event; replay advances cursor without duplication');
  }finally{rmSync(dir,{recursive:true,force:true});}
}
