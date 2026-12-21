/* Provider-agnostic heartbeat and effect recovery contract; no side effects.
 * State names follow ADR 0020. WorkGraph remains the authority for claims and receipts. */
const {canonical}=require('./core.js');
const STATES=Object.freeze(['QUEUED','RUNNING','VERIFYING','REPAIRING','WAITING_EVENT',
  'BLOCKED_AUTH','BLOCKED_HUMAN','BLOCKED_QUOTA','FAILED','COMMITTED','CANCELLED']);
const requireStr=(v,n)=>{if(typeof v!=='string'||!v.trim())throw Error('INVALID_'+n);return v;};
function digest(material, sha256) {
  const hash=sha256(canonical(material));
  if(!/^[0-9a-f]{64}$/.test(hash)) throw Error('INVALID_HASH');
  return hash;
}
function runKey(scheduleId, scheduledFor, sha256) {
  const slot=requireStr(scheduledFor,'SLOT');
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(slot) ||
    !Number.isFinite(Date.parse(slot)) ||
    new Date(slot).toISOString()!==slot.replace(/Z$/,slot.includes('.')?'Z':'.000Z')) throw Error('INVALID_SLOT');
  return digest({schema:'aspace.wake.v1',schedule_id:requireStr(scheduleId,'SCHEDULE'),slot:new Date(slot).toISOString()},sha256);
}
function effectKey(missionId, action, target, revision, sha256) {
  return digest({schema:'aspace.effect.v1',mission_id:requireStr(missionId,'MISSION'),
    action:requireStr(action,'ACTION'),target:requireStr(target,'TARGET'),revision:requireStr(revision,'REVISION')},sha256);
}
function wake(input) {
  if(!input || !Array.isArray(input.missions)) throw Error('INVALID_WAKE');
  if(input.alreadyProcessed===true) return {action:'REUSE'};
  if(input.authorized!==true) return {action:'STOP',state:'BLOCKED_AUTH'};
  if(input.quotaAvailable===false) return {action:'WAIT',state:'BLOCKED_QUOTA'};
  if(input.quotaAvailable!==true) return {action:'WAIT',state:'WAITING_EVENT',reason:'quota_not_verified'};
  const due=input.missions.filter(m=>m.state==='QUEUED' && m.assigned===true && m.due===true);
  if(!due.length) return {action:'QUIET'};
  // No mutation or claim here; actual controller must atomically claim with fencing.
  return {action:'REQUEST_CLAIM',mission_ids:[...new Set(due.map(m=>requireStr(m.mission_id,'MISSION')))]};
}
function recoverEffect(intent, observation) {
  if(!intent || !intent.key || !intent.target || !intent.revision) throw Error('INVALID_INTENT');
  if(intent.authorization!==true) return {action:'STOP',state:'BLOCKED_AUTH'};
  if(intent.status==='committed') {
    if(!intent.receipt || intent.receipt.key!==intent.key || intent.receipt.target!==intent.target ||
       intent.receipt.revision!==intent.revision || intent.receipt.verified!==true ||
       typeof intent.receipt.evidence_ref!=='string' || !intent.receipt.evidence_ref.trim()) throw Error('INVALID_RECEIPT');
    return {action:'REUSE',receipt:intent.receipt};
  }
  if(!observation || observation.key!==intent.key || observation.target!==intent.target ||
     observation.revision!==intent.revision || observation.verified!==true) return {action:'RECONCILE',state:'VERIFYING'};
  if(observation.effect==='present' && typeof observation.evidence_ref==='string' && observation.evidence_ref.trim())
    return {action:'RECORD_RECEIPT',receipt:observation,state:'VERIFYING'};
  if(observation.effect==='absent' && intent.retry_safe===true)
    return {action:'RETRY_SAME_KEY',state:'REPAIRING'};
  return {action:'RECONCILE',state:'VERIFYING'};
}
module.exports={STATES,runKey,effectKey,wake,recoverEffect};
