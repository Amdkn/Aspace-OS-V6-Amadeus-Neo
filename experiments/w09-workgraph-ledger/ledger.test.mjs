import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import EmbeddedPostgres from 'embedded-postgres';

const repo = 1493262659;
const head = 'a'.repeat(40), stale = 'b'.repeat(40);
const proof = 'c'.repeat(64), otherProof = 'd'.repeat(64);
const reserve = 'select w09_lab.reserve($1,$2,$3) as r';
const record = 'select w09_lab.record_proof($1,$2,$3,$4,$5) as r';
const dispatcher = 'w09_lab_dispatcher', verified = 'w09_lab_verified_ci';

test('PG17 durable W09 ledger, no outbound effects', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'aspace-v6-w09-'));
  const listener = createServer();
  await new Promise((ok,err) => listener.listen(0,'127.0.0.1',ok).on('error',err));
  const {port} = listener.address();
  await new Promise(ok => listener.close(ok));
  const server = new EmbeddedPostgres({
    databaseDir: join(directory, 'db'), port, user: 'w09lab',
    password: randomBytes(24).toString('hex'), authMethod: 'scram-sha-256',
    persistent: true, autoRehydrateSymlinks: true,
    onLog: console.error, onError: console.error,
    postgresFlags: ['-c','listen_addresses=127.0.0.1','-c','unix_socket_directories='],
  });
  let running = false;
  async function query(role, sql, values = []) {
    const c = server.getPgClient();
    await c.connect();
    try {
      if (role) await c.query('SET ROLE ' + role); // test constants only
      return (await c.query(sql, values)).rows?.[0]?.r;
    } finally { await c.end(); }
  }
  try {
    await server.initialise();
    await server.start(); running = true;
    await query(null, await readFile(new URL('./ledger.sql',import.meta.url),'utf8'));
    await query(null, `
      CREATE ROLE w09_lab_public NOLOGIN;
      INSERT INTO w09_lab.source_event VALUES (12,'state_changed','ready'), (13,'state_changed','capture'), (14,'state_changed','ready');
    `);
    await t.test('exact PostgreSQL series and segregated access', async ()=>{
      assert.match(await query(null,'select version() r'), /^PostgreSQL 17\.12\b/);
      await assert.rejects(query('w09_lab_public',reserve,[12,repo,head]), {code:'42501'});
      await assert.rejects(query(dispatcher,record,[12,repo,head,300,proof]), {code:'42501'});
      await assert.rejects(query(verified,reserve,[12,repo,head]), {code:'42501'});
      await assert.rejects(query(verified,'select * from w09_lab.admission'), {code:'42501'});
    });
    await t.test('readiness, exact revision and one reservation under concurrency', async ()=>{
      assert.equal(await query(dispatcher,reserve,[13,repo,head]),'not_ready');
      assert.equal(await query(dispatcher,reserve,[12,repo+1,head]),'invalid');
      assert.equal(await query(verified,record,[12,repo,head,300,proof]),'not_reserved');
      const seen=await Promise.all(Array.from({length:12},()=>query(dispatcher,reserve,[12,repo,head])));
      assert.equal(seen.filter(x=>x==='accepted').length,1);
      assert.equal(seen.filter(x=>x==='duplicate').length,11);
      assert.equal(await query(dispatcher,reserve,[12,repo,stale]),'conflict');
    });
    await t.test('one receipt under concurrent acknowledgement; cannot overwrite proof', async ()=>{
      assert.equal(await query(verified,record,[12,repo,stale,300,proof]),'stale');
      const seen=await Promise.all(Array.from({length:12},()=>query(verified,record,[12,repo,head,300,proof])));
      assert.equal(seen.filter(x=>x==='recorded').length,1);
      assert.equal(seen.filter(x=>x==='duplicate').length,11);
      assert.equal(await query(verified,record,[12,repo,head,300,otherProof]),'conflict');
      assert.equal(await query(null,"select evidence_sha256 r from w09_lab.admission where event_id=12"),proof);
    });
    await t.test('restart recovery and aborted claim do not counterfeit completion', async ()=>{
      const c=server.getPgClient(); await c.connect();
      try {
        await c.query('begin');
        await c.query('set local role w09_lab_dispatcher');
        assert.equal((await c.query(reserve,[14,repo,head])).rows[0].r,'accepted');
        await c.query('rollback');
      } finally {await c.end();}
      await server.stop(); running=false;
      await server.start(); running=true;
      assert.equal(await query(verified,record,[12,repo,head,300,proof]),'duplicate');
      assert.equal(await query(verified,record,[14,repo,head,300,proof]),'not_reserved');
      assert.equal(await query(dispatcher,reserve,[14,repo,head]),'accepted');
      assert.equal(await query(null,"select count(*)::int r from w09_lab.admission where evidence_sha256 is not null"),1);
    });
  } finally {
    if (running) await server.stop();
    await rm(directory,{recursive:true,force:true}); // uniquely created scratch only
  }
});
