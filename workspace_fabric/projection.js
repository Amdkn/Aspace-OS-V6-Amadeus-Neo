function planProjection(headers,expected,existing,rows,manifest){
  const eq=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>v===b[i]);
  if(!eq(headers,expected)||!Array.isArray(expected)||new Set(expected).size!==expected.length||expected[0]!=="mission_id")throw Error("PROJECTION_SCHEMA_DRIFT");
  if(!manifest||manifest.complete!==true||manifest.authority!=="aspace_v6"||manifest.managed!==true||!Number.isSafeInteger(manifest.sheetId)||manifest.sheetId<0)throw Error("PROJECTION_AUTHORITY");
  if(!Array.isArray(existing)||!Array.isArray(rows)||rows.length>10000)throw Error("PROJECTION_SHAPE");
  const ids=new Set();const old=new Map();
  for(const [i,r] of existing.entries()){
    if(!Array.isArray(r)||r.length!==expected.length||typeof r[0]!=="string"||!r[0]||old.has(r[0]))throw Error("EXISTING_ROW_INVALID");
    old.set(r[0],{i,r});
  }
  const next=[];
  for(const row of rows){
    if(!row||Object.keys(row).length!==expected.length||expected.some(k=>!Object.prototype.hasOwnProperty.call(row,k)))throw Error("ROW_SCHEMA");
    const id=row.mission_id;
    if(typeof id!=="string"||!id||ids.has(id))throw Error("DUPLICATE_MISSION");
    ids.add(id);
    const values=expected.map(k=>{const v=row[k];if(v===null)return null;if(typeof v==="string"||typeof v==="boolean"||(typeof v==="number"&&Number.isFinite(v)))return v;throw Error("CELL_TYPE");});
    next.push({id,values});
  }
  if([...old.keys()].some(id=>!ids.has(id)))throw Error("MISSING_CANONICAL_ROW");
  const ops=[];let append=existing.length+1;
  for(const {id,values} of next){
    const prev=old.get(id);if(prev&&eq(prev.r,values))continue;
    const rowIndex=prev?prev.i+1:append++;
    // Explicit typed CellData avoids formula injection; this writes only userEnteredValue.
    const cells=values.map(v=>v===null?{}:{userEnteredValue:typeof v==="string"?{stringValue:v}:typeof v==="boolean"?{boolValue:v}:{numberValue:v}});
    ops.push({updateCells:{start:{sheetId:manifest.sheetId,rowIndex,columnIndex:0},rows:[{values:cells}],fields:"userEnteredValue"}});
  }
  return {requests:ops,rows:next.length,updated:ops.length,requiredRows:append};
}
module.exports={planProjection};
