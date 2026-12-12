import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import EmbeddedPostgres from 'embedded-postgres';

const run = promisify(execFile);
const repo = 1493262659, head = 'b02c864b17dd2840fe3b11efc8f96828c5ba1589';
const digest = 'd77d8f2909bf14e9bdbbdf4e5813a2b1ecca37ed0066aac7249c71e9e3910d9d';
const migration = 'supabase/migrations/20261211222705_stap001_estate_foundation.sql';
const dir = fileURLToPath(new URL('../..', import.meta.url));
const evidence = 'https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/blob/' + head + '/' + migration;
const mission = 'V6-W09-M98'; // disposable synthetic mission only
const worker = ['-e',
  "const {createHash}=require('node:crypto');const {readFileSync}=require('node:fs');process.stdout.write(createHash('sha256').update(readFileSync(process.argv[1])).digest('hex'));"];
const independent = ['-c',
  'import hashlib,pathlib,sys;print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest(),end="")'];

test('real local subprocess and verifier close one disposable WorkGraph mission', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'aspace-v6-w09-loop-'));
  const listen = createServer();
  await new Promise((ok,err) => listen.listen(0,'127.0.0.1',ok).on('error',err));
  const {port}=listen.address();
  await new Promise(ok => listen.close(ok));
  const server=new EmbeddedPostgres({databaseDir:join(directory,'db'),port,user:'looplab',
    password:randomBytes(24).toString('hex'),authMethod:'scram-sha-256',persistent:true,
    autoRehydrateSymlinks:true,postgresFlags:['-c','listen_addresses=127.0.0.1','-c','unix_socket_directories='],
    onLog:()=>{},onError:()=>{}});
  let running=false, c;
  try {
    await server.initialise(); await server.start(); running=true;
    c=server.getPgClient(); await c.connect();
    const q=(sql,args)=>c.query(sql,args);
    const value=async(sql,args)=>(await q(sql,args)).rows[0].r;
    for (const f of [migration, 'supabase/tests/workgraph_v2/fixture_fronts.sql',
      'supabase/migrations/20261212040000_workgraph_v2.sql']) {
      if (f===migration) await q('create role service_role;create role anon;create role authenticated');
      await q(await readFile(join(dir,f),'utf8'));
    }
    await q(await readFile(new URL('./ledger.sql',import.meta.url),'utf8'));
    await q("insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance) values ($1,'V6-W09','Disposable check','dot',0,'Compare SHA256 of a public pinned file')",[mission]);
    await q("update aspace_v6.mission set state='ready' where id=$1",[mission]);
    const ready = await value("select id::text r from aspace_v6.mission_event where mission_id=$1 and new_state='ready'",[mission]);
    await assert.rejects(q("update aspace_v6.mission set state='done' where id=$1",[mission]),/sans reçu/);
    await q("insert into w09_lab.source_event select id,event_type,new_state from aspace_v6.mission_event where id=$1", [ready]);
    const roleCall=async (role,sql,args)=>{
      await q('begin');
      try {
        await q('set local role '+role);
        const result=await value(sql,args);
        await q('commit'); return result;
      } catch(e){await q('rollback');throw e;}
    };
    const reserveSql='select w09_lab.reserve($1,$2,$3) r';
    assert.equal(await roleCall('w09_lab_dispatcher',reserveSql,[ready,repo,head]),'accepted');
    assert.equal(await roleCall('w09_lab_dispatcher',reserveSql,[ready,repo,head]),'duplicate');
    await q("update aspace_v6.mission set state='running' where id=$1 and state='ready'",[mission]);
    const opts={cwd:dir,timeout:5000,maxBuffer:256};
    const [res, verification]=await Promise.all([
      run(process.execPath,[...worker,migration],opts),
      run('python3',[...independent,migration],opts),
    ]);
    function checked(candidate, verifier) {
      if (candidate!==digest || verifier!==digest) throw new Error('independent digest mismatch');
      return verifier;
    }
    assert.throws(()=>checked('f'.repeat(64),verification.stdout), /digest mismatch/);
    const verified=checked(res.stdout,verification.stdout);
    // An isolated run number, not a fabricated GitHub Actions ID.
    const proofSql='select w09_lab.record_proof($1,$2,$3,$4,$5) r';
    assert.equal(await roleCall('w09_lab_verified_ci',proofSql,[ready,repo,head,1,verified]),'recorded');
    await q('begin');
    try {
      await q(`insert into aspace_v6.mission_receipt(mission_id,evidence_url,evidence_sha256,verified_by)
        select $1,$2,evidence_sha256,'ci' from w09_lab.admission
        where event_id=$3 and approved_head=$4 and provider_run=1`, [mission,evidence,ready,head]);
      assert.equal((await q("update aspace_v6.mission set state='done' where id=$1 and state='running'",[mission])).rowCount,1);
      await q('commit');
    } catch(e){await q('rollback');throw e;}
    assert.equal(await roleCall('w09_lab_verified_ci',proofSql,[ready,repo,head,1,verified]),'duplicate');
    assert.equal(await value('select count(*)::int r from aspace_v6.mission_receipt where mission_id=$1',[mission]),1);
    assert.deepEqual(await value("select array_agg(new_state order by id) r from aspace_v6.mission_event where mission_id=$1 and event_type='state_changed'",[mission]),['ready','running','done']);
    assert.equal(await value('select evidence_sha256 r from aspace_v6.mission_receipt where mission_id=$1',[mission]),digest);
  } finally {
    if(c)await c.end();
    if(running)await server.stop();
    await rm(directory,{recursive:true,force:true});
  }
});
