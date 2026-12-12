"""Offline verifier for V6 docs release evidence. No network, credentials or writes."""
import hashlib
import json

CHECKS = {
    "V6 STAP-001 migration": 450649481,
    "V6 mission receipt proof": 450578935,
    "V6 release canary policy": 450671614,
    "workgraph-v2-rehearsal": 450668511,
}
SCHEMA = "aspace.v6.release-docs.v1"
REPO = "Amdkn/Aspace-OS-V6-Amadeus-Neo"

def verify(pre_bytes, post_bytes, pr, exact_head_runs):
    """pr and exact_head_runs must come from direct, exact GitHub API reads."""
    pre, post = json.loads(pre_bytes), json.loads(post_bytes)
    expected = {"repo": REPO, "schema": SCHEMA, "base_ref": "main",
                "number": pr["number"], "head_sha": pr["head_sha"]}
    for key,value in expected.items():
        if pre.get(key) != value or post.get(key) != value:
            raise ValueError(f"mismatched release {key}")
    if pr.get("merged") is not True or post.get("merge_sha") != pr.get("merge_commit_sha"):
        raise ValueError("missing or different recorded merge")
    if hashlib.sha256(pre_bytes).hexdigest() != post.get("premerge_sha256"):
        raise ValueError("pre-merge receipt bytes changed")
    if post != {**pre, "merge_sha": pr["merge_commit_sha"],
                "premerge_sha256": hashlib.sha256(pre_bytes).hexdigest()}:
        raise ValueError("post-merge receipt changed the approved evidence")
    if set(pre["checks"]) != set(CHECKS) or len(set(pre["checks"].values())) != len(CHECKS):
        raise ValueError("incomplete or duplicated evidence")
    for name, workflow_id in CHECKS.items():
        trusted = [run for run in exact_head_runs if run.get("id") == pre["checks"][name]]
        if len(trusted) != 1 or any(trusted[0].get(k) != v for k,v in {
            "name": name, "workflow_id": workflow_id, "status": "completed",
            "conclusion": "success",
        }.items()):
            raise ValueError(f"unverified trusted CI run: {name}")
    return {"pr": pr["number"], "merge_sha": pr["merge_commit_sha"], "checks": len(CHECKS)}
