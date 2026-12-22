"""Private, evidence-bound memory handoff through native SHF continuity."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from shf.continuity import ContinuityStore, sha256_hex

CAPABILITY_ID="amadeus.shf.memory_resume"
REF_KEYS={"main","memory","release","adr_review"}
ROOT=Path(__file__).resolve().parents[2]

def prepare(path, expected_sha, refs, mandate_rev, spec_rev):
    raw=Path(path).read_bytes()
    actual=hashlib.sha256(raw).hexdigest()
    if actual!=expected_sha.lower(): raise ValueError("CHECKPOINT_HASH_MISMATCH")
    if set(refs)!=REF_KEYS or not all(re.fullmatch("[0-9a-f]{40}",v) for v in refs.values()):
        raise ValueError("INVALID_REF_SET")
    if not mandate_rev or not spec_rev: raise ValueError("MISSING_REVISIONS")
    data=json.loads(raw.decode("utf-8-sig"))
    delta=data["session_reconciliation"]
    if delta["schema"]!="genesis-session-reconciliation-v1": raise ValueError("UNKNOWN_SCHEMA")
    if data["commit"]!=refs["memory"] or any(delta["github_verified"].get(k)!=v for k,v in refs.items()):
        raise ValueError("REFERENCE_DRIFT")
    sources=delta["sources"]
    if not isinstance(sources,list) or not sources: raise ValueError("MISSING_SOURCES")
    ids=set()
    for source in sources:
        u=urlsplit(source["url"])
        if u.scheme!="https" or u.netloc!="chatgpt.com" or not re.fullmatch(r"/c/[0-9a-f-]{36}",u.path):
            raise ValueError("INVALID_SOURCE")
        if u.path in ids: raise ValueError("DUPLICATE_SOURCE")
        ids.add(u.path)
    coverage=delta.get("coverage")
    if not isinstance(coverage,str) or not coverage.strip(): raise ValueError("MISSING_COVERAGE")
    context=dict(schema="aspace.shf.memory-review.v1",execution_authorized=False,
                 evidence_status="INTERFACE_EXCERPTS_NOT_INDEPENDENT_VERDICT",
                 sources=sources,routing=delta.get("routing",{}),coverage=coverage,
                 evidence_sha256=actual,refs=refs,mandate_rev=mandate_rev,spec_rev=spec_rev)
    packet=dict(schema="aspace.shf.memory-resume.v1",capability=CAPABILITY_ID,
                evidence_sha256=actual,context_sha256=sha256_hex(context),source_count=len(sources),
                refs=refs,mandate_rev=mandate_rev,spec_rev=spec_rev,execution_authorized=False)
    return packet,context

def _existing(store,mission,packet):
    rows=store.load_checkpoints(mission)
    if not rows: return None
    if len(rows)!=1 or rows[0]["step_id"]!="memory-review" or rows[0]["payload"]!=packet:
        raise ValueError("CHECKPOINT_CONFLICT_OR_REVISION_DRIFT")
    return rows[0]

def stage(store,mission,packet,worker):
    resource="memory-review:"+mission
    fence=store.acquire_lease(resource,worker,mission,ttl_s=60)
    try:
        previous=_existing(store,mission,packet)
        if previous: return dict(action="REUSE",checkpoint_sha256=previous["sha256"],fence=fence)
        digest=store.save_checkpoint(resource,mission,0,"memory-review","REVIEW_READY",packet,worker,fence)
        return dict(action="STAGED",checkpoint_sha256=digest,fence=fence)
    finally: store.release_lease(resource,worker,fence)

def resume(store,mission,packet,context,worker):
    resource="memory-review:"+mission
    fence=store.acquire_lease(resource,worker,mission,ttl_s=60)
    try:
        previous=_existing(store,mission,packet)
        if previous is None: raise ValueError("MISSING_STAGED_CHECKPOINT")
        if sha256_hex(context)!=packet["context_sha256"]: raise ValueError("CONTEXT_MISMATCH")
        return dict(action="REVIEW_ONLY",checkpoint_sha256=previous["sha256"],fence=fence,context=context)
    finally: store.release_lease(resource,worker,fence)

def _private(path):
    p=Path(path).resolve()
    if p.is_relative_to(ROOT): raise ValueError("PRIVATE_PATH_IN_CHECKOUT")
    return p

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("stage","resume"))
    p.add_argument("--checkpoint",type=Path,required=True)
    p.add_argument("--expected-sha256",required=True)
    p.add_argument("--ref",action="append",required=True)
    p.add_argument("--mandate-rev",required=True)
    p.add_argument("--spec-rev",required=True)
    p.add_argument("--mission",required=True)
    p.add_argument("--worker",required=True)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    refs=dict(s.split("=",1) for s in a.ref)
    if len(refs)!=len(a.ref): raise ValueError("DUPLICATE_REF")
    checkpoint=_private(a.checkpoint); db=_private(a.db)
    out=_private(a.out) if a.out else None
    if a.phase=="resume" and out is None: raise ValueError("PRIVATE_OUTPUT_REQUIRED")
    if len({x for x in (checkpoint,db,out) if x is not None})!=(3 if out else 2): raise ValueError("PATH_COLLISION")
    packet,context=prepare(checkpoint,a.expected_sha256,refs,a.mandate_rev,a.spec_rev)
    if a.phase=="resume" and not db.is_file(): raise ValueError("MISSING_REHEARSAL_DB")
    store=ContinuityStore(db)
    result=stage(store,a.mission,packet,a.worker) if a.phase=="stage" else resume(store,a.mission,packet,context,a.worker)
    if out:
        out.parent.mkdir(parents=True,exist_ok=True)
        tmp=out.with_suffix(out.suffix+".tmp")
        tmp.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf-8")
        tmp.replace(out)
    print(json.dumps({k:v for k,v in result.items() if k!="context"}))
if __name__=="__main__": main()

