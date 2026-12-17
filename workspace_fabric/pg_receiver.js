async function commitViaPg(client, checked){
  if(!client||typeof client.query!=="function")throw Error("CLIENT_REQUIRED");
  await client.query("BEGIN");
  try{
    const result=await client.query("select aspace_v6.workspace_commit_batch($1,$2,$3) as ack",[checked.scope,checked.wire,checked.digest]);
    const ack=result.rows?.[0]?.ack;
    if(!ack||ack.durable!==true||ack.scope!==checked.scope||ack.digest!==checked.digest)throw Error("INVALID_DB_ACK");
    // Return nothing until the transaction commits. A lost COMMIT response is ambiguous: caller retries same batch.
    await client.query("COMMIT");
    return ack;
  }catch(err){
    try{await client.query("ROLLBACK")}catch(_){}
    throw err;
  }
}
module.exports={commitViaPg};
