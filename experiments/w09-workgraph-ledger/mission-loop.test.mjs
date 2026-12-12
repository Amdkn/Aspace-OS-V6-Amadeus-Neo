import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash, randomBytes } from 'node:crypto';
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

test('real local subprocess and verifier close disposable WorkGraph missions', async t => {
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
    await t.test('bounded batch resumes after a lost database session without repeating work', async t => {
      const began = performance.now();
      const jobs = new Map();
      let launches = 0;
      async function reserve(id) {
        await q("insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance) values ($1,'V6-W09','Batch lab check','dot',0,'Pinned file hash')",[id]);
        await q("update aspace_v6.mission set state='ready' where id=$1",[id]);
        const event = await value("select id::text r from aspace_v6.mission_event where mission_id=$1 and new_state='ready'",[id]);
        await q("insert into w09_lab.source_event select id,event_type,new_state from aspace_v6.mission_event where id=$1",[event]);
        assert.equal(await roleCall('w09_lab_dispatcher',reserveSql,[event,repo,head]),'accepted');
        await q("update aspace_v6.mission set state='running' where id=$1",[id]);
        return event;
      }
      async function close(id, event) {
        await q('begin');
        try {
          const state = await value("select state r from aspace_v6.mission where id=$1 for update",[id]);
          if (state === 'done') { await q('commit'); return false; }
          assert.equal(state,'running');
          assert.equal((await q(`insert into aspace_v6.mission_receipt(mission_id,evidence_url,evidence_sha256,verified_by)
            select $1,$2,a.evidence_sha256,'ci' from w09_lab.admission a
            join aspace_v6.mission_event e on e.id=a.event_id and e.mission_id=$1
            where a.event_id=$3 and a.approved_head=$4 and a.provider_run is not null`,
            [id,evidence,event,head])).rowCount,1);
          assert.equal((await q("update aspace_v6.mission set state='done' where id=$1 and state='running'",[id])).rowCount,1);
          await q('commit');
          return true;
        } catch(e) { await q('rollback'); throw e; }
      }
      // At most two worker/verifier pairs at a time. No hosted jobs or credentials.
      for (let wave=0; wave<5; wave++) {
        const pair=[];
        for (let i=0;i<2;i++) {
          const id='V6-W09-M'+(80+wave*2+i);
          const event=await reserve(id);
          jobs.set(id,event);
          pair.push([id,event]);
        }
        const verifiedPair=await Promise.all(pair.map(async ([id,event])=>{
          launches++;
          const [a,b]=await Promise.all([run(process.execPath,[...worker,migration],opts),
            run('python3',[...independent,migration],opts)]);
          return [id,event,checked(a.stdout,b.stdout)];
        }));
        for (const [,event,bytes] of verifiedPair)
          assert.equal(await roleCall('w09_lab_verified_ci',proofSql,[event,repo,head,100+Number(event),bytes]),'recorded');
        for (const [id,event] of pair) if (id !== 'V6-W09-M89') assert.equal(await close(id,event),true);
      }
      const last='V6-W09-M89', event=jobs.get(last);
      // Simulate exit after a durable proof but before committing the mission receipt.
      await q('begin');
      assert.equal((await q("insert into aspace_v6.mission_receipt(mission_id,evidence_url,evidence_sha256,verified_by) values($1,$2,$3,'ci')",[last,evidence,digest])).rowCount,1);
      await c.end(); c=undefined;
      c=server.getPgClient(); await c.connect();
      assert.equal(await value("select count(*)::int r from aspace_v6.mission_receipt where mission_id=$1",[last]),0);
      assert.equal(await value("select evidence_sha256 r from w09_lab.admission where event_id=$1",[event]),digest);
      assert.equal(await close(last,event),true);
      for (const [id,event] of jobs) assert.equal(await close(id,event),false);
      assert.equal(launches,10);
      assert.equal(await value("select count(*)::int r from aspace_v6.mission where id=any($1::text[]) and state='done'",[[...jobs.keys()]]),10);
      assert.equal(await value("select count(*)::int r from aspace_v6.mission_receipt where mission_id=any($1::text[])",[[...jobs.keys()]]),10);
      t.diagnostic(JSON.stringify({missions:10,verified:10,receipts:10,replayedWorkers:0,
        maxWorkerPairs:2,wallMs:Math.round(performance.now()-began),scope:'local pinned-byte fixture; excludes setup'}));
    });

    if (process.env.W09_VERIFY_PUBLIC_CI === '1') {
      await t.test('read-only public GitHub evidence closes a disposable verification mission', async t => {
        const [repoId, runId, expectedHead] =
          [1493262659,48991941857,'015dc6a4e69093278db23a9a90f97ead8ce85077'];
        const workerPath = fileURLToPath(new URL('./verify_workgraph_ci.py',import.meta.url));
        const provider = JSON.parse((await run('python3',[workerPath],
          {cwd:dir,timeout:20000,maxBuffer:4096})).stdout);
        assert.deepEqual(provider.fields, ['aspace.v6.public-workgraph-ci.v1',repoId,17,
          450668511,runId,1,150688284133,13,expectedHead,'success']);
        assert.equal(createHash('sha256').update(JSON.stringify(provider.fields)).digest('hex'),provider.sha256);
        assert.equal(provider.altered_metadata_refused,6);
        const id='V6-W09-M97', url='https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/actions/runs/'+runId;
        await q("insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance) values ($1,'V6-W09','Verify pinned public CI evidence','dot',0,'Verified exact run, attempt and job step')",[id]);
        await q("update aspace_v6.mission set state='ready' where id=$1",[id]);
        const event=await value("select id::text r from aspace_v6.mission_event where mission_id=$1 and new_state='ready'",[id]);
        await q("insert into w09_lab.source_event select id,event_type,new_state from aspace_v6.mission_event where id=$1",[event]);
        assert.equal(await roleCall('w09_lab_dispatcher',reserveSql,[event,repoId,expectedHead]),'accepted');
        await q("update aspace_v6.mission set state='running' where id=$1",[id]);
        const argumentsForProof=[event,repoId,expectedHead,runId,provider.sha256];
        assert.equal(await roleCall('w09_lab_verified_ci',proofSql,[event,repoId,head,runId,provider.sha256]),'stale');
        assert.equal(await roleCall('w09_lab_verified_ci',proofSql,argumentsForProof),'recorded');
        await q('begin');
        try {
          assert.equal((await q(`insert into aspace_v6.mission_receipt(mission_id,evidence_url,evidence_sha256,verified_by)
            select $1,$2,evidence_sha256,'ci' from w09_lab.admission
            where event_id=$3 and approved_head=$4 and provider_run=$5`,[id,url,event,expectedHead,runId])).rowCount,1);
          assert.equal((await q("update aspace_v6.mission set state='done' where id=$1 and state='running'",[id])).rowCount,1);
          await q('commit');
        } catch(e) { await q('rollback'); throw e; }
        assert.equal(await roleCall('w09_lab_verified_ci',proofSql,argumentsForProof),'duplicate');
        assert.equal(await value("select count(*)::int r from aspace_v6.mission_receipt where mission_id=$1",[id]),1);
        assert.equal(await value("select state r from aspace_v6.mission where id=$1",[id]),'done');
        t.diagnostic(JSON.stringify({providerRun:runId,sha256:provider.sha256,
          receipts:1,alteredMetadataRefused:6,scope:'external evidence read; local verification mission only'}));
      });
    }
  } finally {
    if(c)await c.end();
    if(running)await server.stop();
    await rm(directory,{recursive:true,force:true});
  }
});
