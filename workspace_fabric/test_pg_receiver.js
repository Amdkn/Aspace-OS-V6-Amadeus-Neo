const {commitViaPg}=require('./pg_receiver.js');
async function adapterTests(commitViaPg){
  const checked={scope:"fixture-root",wire:"{}",digest:"fixture"};
  const ack={scope:checked.scope,digest:checked.digest,durable:true};
  let calls=[];let fault=null;
  const client={async query(sql,args){calls.push({sql,args});if(sql===fault)throw Error("INTERRUPTED");return {rows:[{ack}]}}};
  let n=0;const ok=v=>{if(!v)throw Error("ASSERT");n++};
  ok(await commitViaPg(client,checked)===ack);
  ok(calls.map(c=>c.sql).join("|")==="BEGIN|select aspace_v6.workspace_commit_batch($1,$2,$3) as ack|COMMIT");
  ok(calls[1].args[0]===checked.scope&&calls[1].args[1]===checked.wire&&calls[1].args[2]===checked.digest);
  calls=[];fault="COMMIT";let rejected=false;try{await commitViaPg(client,checked)}catch(e){rejected=e.message==="INTERRUPTED"}
  ok(rejected&&calls.at(-1).sql==="ROLLBACK");
  return n;
}
adapterTests(commitViaPg).then(n=>console.log('WF02 pg adapter assertions:',n)).catch(e=>{console.error(e);process.exitCode=1;});
