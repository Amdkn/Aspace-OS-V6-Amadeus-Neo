const {planProjection}=require('./projection.js');
function projectionTests(planProjection){
 let n=0;const ok=v=>{if(!v)throw Error("ASSERT");n++};const rejects=(f,m)=>{try{f()}catch(e){ok(e.message===m);return}throw Error("EXPECTED "+m)};
 const h=["mission_id","title","state"],m={complete:true,authority:"aspace_v6",managed:true,sheetId:15};
 const rows=[{mission_id:"M1",title:"=IMPORTDATA(\"https://invalid.test\")",state:"running"},{mission_id:"M2",title:"next",state:null}];
 const existing=[["M1","old","ready"]];
 const run=(a=existing,b=rows,c=m,d=h)=>planProjection(d,h,a,b,c);
 const p=run();
 ok(p.rows===2&&p.updated===2&&p.requiredRows===3);
 ok(p.requests[0].updateCells.rows[0].values[1].userEnteredValue.stringValue===rows[0].title);
 ok(!("formulaValue" in p.requests[0].updateCells.rows[0].values[1].userEnteredValue));
 ok(p.requests[1].updateCells.rows[0].values[2].userEnteredValue===undefined);
 ok(p.requests[0].updateCells.start.rowIndex===1&&p.requests[1].updateCells.start.rowIndex===2);
 ok(run(rows.map(r=>h.map(k=>r[k]))).updated===0);
 rejects(()=>run(existing,[rows[1]]),"MISSING_CANONICAL_ROW");
 rejects(()=>run(existing,[rows[0],rows[0]]),"DUPLICATE_MISSION");
 rejects(()=>run(existing,rows,{...m,complete:false}),"PROJECTION_AUTHORITY");
 rejects(()=>run(existing,rows,m,["title","mission_id","state"]),"PROJECTION_SCHEMA_DRIFT");
 rejects(()=>run(existing,[{...rows[0],extra:"x"}]),"ROW_SCHEMA");
 rejects(()=>run([existing[0],existing[0]]),"EXISTING_ROW_INVALID");
 return n;
}
console.log('WF02 projection assertions:',projectionTests(planProjection));
