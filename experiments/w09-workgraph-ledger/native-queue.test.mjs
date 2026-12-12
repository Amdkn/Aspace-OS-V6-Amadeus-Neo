import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';
import { createHash, randomBytes } from 'node:crypto';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import EmbeddedPostgres from 'embedded-postgres';

const source = process.env.W09_PGMQ_SQL;
const revision = '7fd411d8ffd53b5313039f59167124c861d46430';
const digest = '65b9302faa660539584769a572b57f2df76ccf1b3a2153c37cefc57b8db633e9';
const repo = 1493262659;
const realEvidence = process.env.W09_VERIFY_PUBLIC_CI === '1';
const head = realEvidence ? '3a6a5c85857b8100290bde670356ea4163a5f93f'
  : 'b02c864b17dd2840fe3b11efc8f96828c5ba1589';

test('upstream PGMQ delivery feeds a bounded isolated WorkGraph admission',
  {skip: !source && 'Set W09_PGMQ_SQL to the pinned upstream SQL (no network in test)'}, async t => {
  const pgmq = await readFile(source);
  assert.equal(createHash('sha256').update(pgmq).digest('hex'), digest);
  const directory=await mkdtemp(join(tmpdir(),'aspace-v6-w09-pgmq-'));
  const listener=createServer();
  await new Promise((ok,err)=>listener.listen(0,'127.0.0.1',ok).on('error',err));
  const {port}=listener.address();
  await new Promise(ok=>listener.close(ok));
  const server=new EmbeddedPostgres({databaseDir:join(directory,'db'),port,user:'w09queuelab',
    password:randomBytes(24).toString('hex'),authMethod:'scram-sha-256',persistent:true,
    autoRehydrateSymlinks:true,postgresFlags:['-c','listen_addresses=127.0.0.1','-c','unix_socket_directories='],
    onLog:()=>{},onError:()=>{}});
  let running=false, c;
  try {
    await server.initialise(); await server.start(); running=true;
    c=server.getPgClient(); await c.connect();
    const q=(sql,args)=>c.query(sql,args);
    const one=async(sql,args)=>(await q(sql,args)).rows[0].r;
    const file=async path=>q(await readFile(new URL(path,import.meta.url),'utf8'));
    await q('create role service_role; create role anon; create role authenticated');
    await file('../../supabase/migrations/20261211222705_stap001_estate_foundation.sql');
    await file('../../supabase/tests/workgraph_v2/fixture_fronts.sql');
    await file('../../supabase/migrations/20261212040000_workgraph_v2.sql');
    await q(pgmq.toString('utf8'));
    await q("select pgmq.create('v6_missions')");
    await file('../../supabase/workgraph/durable_outbox.sql');
    await file('./ledger.sql');

    for(const [n, needsGo] of [[91,false],[92,true],[93,false]]) {
      const id='V6-W09-M'+n;
      await q("insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance,needs_go) values ($1,'V6-W09','Synthetic queue admission','dot',0,'Verify queue delivery and reservation',$2)",[id,needsGo]);
      await q("update aspace_v6.mission set state='ready' where id=$1",[id]);
      if(n===93) await q("update aspace_v6.mission set state='blocked' where id=$1",[id]);
    }
    const selected="select id::text r from aspace_v6.mission_event where mission_id='V6-W09-M91' and new_state='ready'";
    const event=await one(selected);
    // It matches the expected pointer format but has no producer-side receipt.
    await q("select pgmq.send('v6_missions',jsonb_build_object('schema','aspace.v6.event-pointer.v1','event_id',$1::text))",[event]);
    const pump='select aspace_v6.pump_workgraph_events(100) r';
    await q('begin');
    assert.deepEqual(await one(pump),{queued:7,consumed:7,quarantined:1});
    await q('rollback');
    assert.equal(await one('select count(*)::int r from aspace_v6.mission_event_delivery'),0);
    assert.equal(await one('select count(*)::int r from pgmq.a_v6_missions'),0);
    assert.deepEqual(await one(pump),{queued:7,consumed:7,quarantined:1});
    assert.equal(await one('select count(*)::int r from pgmq.a_v6_missions'),8);
    assert.deepEqual(await one(pump),{queued:0,consumed:0,quarantined:0});
    assert.equal(await one('select count(*)::int r from pgmq.q_v6_missions'),0);

    // Admission reads only consumed canonical events, never raw message input.
    const recovered=await q(`insert into w09_lab.source_event
      select e.id,e.event_type,e.new_state from aspace_v6.mission_event_delivery d
      join aspace_v6.mission_event e on e.id=d.event_id
      join aspace_v6.mission m on m.id=e.mission_id
      where d.consumed_at is not null and e.new_state='ready' and e.event_type='state_changed'
      and m.state='ready' and not m.needs_go
      on conflict do nothing returning id::text`);
    assert.deepEqual(recovered.rows,[{id:event}]);
    await q('set role w09_lab_dispatcher');
    assert.equal(await one('select w09_lab.reserve($1,$2,$3) r',[event,repo,head]),'accepted');
    assert.equal(await one('select w09_lab.reserve($1,$2,$3) r',[event,repo,head]),'duplicate');
    await q('reset role');
    assert.equal(await one('select count(*)::int r from w09_lab.admission'),1);
    assert.equal(await one('select count(*)::int r from aspace_v6.mission_receipt'),0);
    await assert.rejects(q("update aspace_v6.mission set state='done' where id='V6-W09-M91'"),/sans reçu/);
    assert.equal(await one("select state r from aspace_v6.mission where id='V6-W09-M91'"),'ready');
    if (realEvidence) {
      const verifier = fileURLToPath(new URL('./verify_workgraph_ci.py',import.meta.url));
      const result = await promisify(execFile)('python3',[verifier,'--saga-projection'],
        {timeout:20000,maxBuffer:4096});
      const proof=JSON.parse(result.stdout);
      assert.deepEqual(proof.fields,['aspace.v6.public-workgraph-ci.v1',repo,17,
        450668511,49023201388,1,150789488530,13,head,'success']);
      assert.equal(proof.altered_metadata_refused,6);
      assert.equal(createHash('sha256').update(JSON.stringify(proof.fields)).digest('hex'),proof.sha256);

      await q('set role w09_lab_verified_ci');
      const put='select w09_lab.record_proof($1,$2,$3,$4,$5) r';
      assert.equal(await one(put,[event,repo,'f'.repeat(40),49023201388,proof.sha256]),'stale');
      assert.equal(await one(put,[event,repo,head,49023201388,proof.sha256]),'recorded');
      assert.equal(await one(put,[event,repo,head,49023201388,proof.sha256]),'duplicate');
      await q('reset role');

      async function finalize() {
        await q('begin');
        const current=await one("select state r from aspace_v6.mission where id='V6-W09-M91' for update");
        if(current==='done') { await q('commit'); return 0; }
        assert.equal(current,'ready');
        const receipt=await q(`insert into aspace_v6.mission_receipt(mission_id,evidence_url,evidence_sha256,verified_by)
          select e.mission_id,$1,a.evidence_sha256,'ci' from aspace_v6.mission_event e
          join aspace_v6.mission_event_delivery d on d.event_id=e.id
          join w09_lab.admission a on a.event_id=d.event_id
          where e.id=$2 and d.consumed_at is not null and a.repository_id=$3 and a.approved_head=$4
          and a.provider_run=$5 and a.evidence_sha256=$6 and e.mission_id='V6-W09-M91'`,
          ['https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/actions/runs/49023201388',
            event,repo,head,49023201388,proof.sha256]);
        assert.equal(receipt.rowCount,1);
        assert.equal((await q("update aspace_v6.mission set state='done' where id='V6-W09-M91' and state='ready'")).rowCount,1);
        await q('commit');
        return 1;
      }
      assert.equal(await finalize(),1);
      assert.equal(await finalize(),0);
      assert.equal(await one('select count(*)::int r from aspace_v6.mission_receipt'),1);
      assert.equal(await one("select state r from aspace_v6.mission where id='V6-W09-M92'"),'ready');
      assert.equal(await one("select state r from aspace_v6.mission where id='V6-W09-M93'"),'blocked');
      t.diagnostic(JSON.stringify({publicRun:49023201388,sha256:proof.sha256,receipts:1,replayWrites:0,
        scope:'real public CI proof; disposable queue and mission, no provider dispatch'}));
    }
    t.diagnostic(JSON.stringify({scope:'upstream SQL on disposable PG17; not Supabase hosted',
      revision,sha256:digest,consumed:7,quarantined:1,admitted:1,goSkipped:1,staleSkipped:1,done:realEvidence ? 1 : 0}));
  } finally {
    if(c) await c.end();
    if(running) await server.stop();
    await rm(directory,{recursive:true,force:true});
  }
});
