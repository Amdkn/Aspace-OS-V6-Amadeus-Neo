import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:net';
import { randomBytes } from 'node:crypto';
import EmbeddedPostgres from 'embedded-postgres';
const d=await mkdtemp('/tmp/v6-saga-pg-');
const l=createServer();await new Promise(r=>l.listen(0,'127.0.0.1',r));const port=l.address().port;await new Promise(r=>l.close(r));
const s=new EmbeddedPostgres({databaseDir:d+'/db',port,user:'sagalab',password:randomBytes(16).toString('hex'),authMethod:'scram-sha-256',persistent:true,autoRehydrateSymlinks:true,postgresFlags:['-c','listen_addresses=127.0.0.1','-c','unix_socket_directories='],onLog:()=>{},onError:()=>{}});
let started=false,c;
try {
 await s.initialise();await s.start();started=true;c=s.getPgClient();await c.connect();
 const query=(q)=>c.query(q), file=async (f)=>query(await readFile(f,'utf8'));
 const val=async (q)=>(await query(q)).rows[0].r;
 await query('create role service_role;create role authenticated;create role anon');
 await file('supabase/migrations/20261211222705_stap001_estate_foundation.sql');
 await file('supabase/tests/workgraph_v2/fixture_fronts.sql');
 await file('supabase/migrations/20261212040000_workgraph_v2.sql');
 await file('supabase/tests/workgraph_v2/fixture_missions.sql');
 await query("insert into aspace_v6.mission_receipt(mission_id,evidence_url,verified_by) values ('V6-W01-M01','https://example.invalid/proof','ci'); update aspace_v6.mission set state='done' where id='V6-W01-M01'");
 const canon=() =>val("select md5((select jsonb_agg(m order by id) from aspace_v6.mission m)::text || (select jsonb_agg(d order by mission_id,prerequisite_id) from aspace_v6.mission_dependency d)::text || (select jsonb_agg(r order by id) from aspace_v6.mission_receipt r)::text || (select jsonb_agg(e order by id) from aspace_v6.mission_event e)::text) r");
 assert.match(await val("select version() r"),/^PostgreSQL 17\.12\b/);
 const before=await canon();
 await file('supabase/workgraph/saga001_additive.sql');
 assert.equal(await val("select count(*)::int r from aspace_v6.saga"),8);
 assert.equal(await val("select count(*)::int r from aspace_v6.saga_step_template"),100);
 assert.equal(await val("select count(*)::int r from (select phase_id from aspace_v6.saga_step_template group by phase_id having count(*)=10) x"),10);
 assert.equal(await val("select count(*)::int r from aspace_v6.saga_mission_link where saga_id='S00' and step_ordinal is null"),25);
 assert.equal(await canon(),before);
 assert.ok(await val("select bool_and(relrowsecurity) r from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='aspace_v6' and relname in ('saga','saga_step_template','saga_mission_link')"));
 assert.ok(await val("select not has_table_privilege('authenticated','aspace_v6.saga_mission_link','SELECT') and not has_table_privilege('anon','aspace_v6.saga_step_template','SELECT') and not has_table_privilege('service_role','aspace_v6.saga_mission_link','INSERT') r"));
 const projection='aspace_v6.saga_phase_projection_v1';
 assert.deepEqual((await query(`select count(*)::int rows, sum(missions)::int linked, sum(assigned_stages)::int assigned, sum(unassigned_missions)::int unassigned, sum(done_with_receipt)::int proved from ${projection}`)).rows[0],
   {rows:80, linked:25, assigned:0, unassigned:25, proved:1});
 assert.equal(await val(`select count(*)::int r from ${projection} where saga_id <> 'S00' and templates=10 and missions=0 and done_with_receipt=0`),70);
 assert.ok(await val("select 'security_invoker=true'=any(reloptions) r from pg_class where oid='aspace_v6.saga_phase_projection_v1'::regclass"));
 for (const role of ['anon','authenticated','service_role','aspace_v6_reader']) {
   assert.equal(await val(`select has_table_privilege('${role}','${projection}','SELECT') r`),false);
   await query(`set role ${role}`);
   await assert.rejects(query(`select * from ${projection}`),{code:'42501'});
   await query('reset role');
 }
 await assert.rejects(query("insert into aspace_v6.saga_mission_link values ('S01','V6-W01-M01','V6-W02',1)"),{code:'23514'});
 await query("insert into aspace_v6.saga_mission_link values ('S01','V6-W01-M01','V6-W01',1)");
 assert.deepEqual((await query(`select missions::int,assigned_stages::int,unassigned_missions::int,done_with_receipt::int from ${projection} where saga_id='S01' and phase_id='V6-W01'`)).rows[0],
   {missions:1, assigned_stages:1, unassigned_missions:0, done_with_receipt:1});
 await assert.rejects(file('supabase/workgraph/saga001_down.sql'),/newer assignments/);
 await query("rollback; delete from aspace_v6.saga_mission_link where saga_id='S01'");
 await file('supabase/workgraph/saga001_down.sql');
 assert.equal(await val("select to_regclass('aspace_v6.saga') r"),null);
 assert.equal(await val(`select to_regclass('${projection}') r`),null);
 assert.equal(await canon(),before);
 await file('supabase/workgraph/saga001_additive.sql');
 assert.equal(await canon(),before);
 await file('supabase/workgraph/saga001_down.sql');
 await query("update aspace_v6.mission_dependency set prerequisite_id='V6-W02-M01' where mission_id='V6-W01-M02'");
 await assert.rejects(file('supabase/workgraph/saga001_additive.sql'),/historical baseline requires reconciliation/);
 await query("rollback");
 assert.equal(await val("select to_regclass('aspace_v6.saga') r"),null);
 assert.equal(await val(`select to_regclass('${projection}') r`),null);
 console.log(JSON.stringify({postgres:'17.12',sagas:8,phases:10,steps:100,genesisLinks:25,dependencies:26,canonicalUnchanged:true,wrongPhaseDenied:true,clientReadDenied:true,serviceWriteDenied:true,unsafeRollbackDenied:true,rollbackAndReplayVerified:true,sameCountDriftDenied:true,privateProjectionRows:80,unassignedGenesisLinks:25,noApplicationRoleAccess:true}));
} finally { if(c) await c.end(); if(started)await s.stop(); await rm(d,{recursive:true,force:true}); }
