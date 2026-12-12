"""V6 release engine: isolated canary and owner-approved static docs on main."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPO = "Amdkn/Aspace-OS-V6-Amadeus-Neo"
BASE = "release-canary"
PREFIX = "canary/v6-release-"
CANARY_FILE = "release-canary/receipt-canary.txt"
LABEL = "type:preuve"
DOCS_PREFIX = "release/v6-docs-"
DOCS_LABEL = "release:docs-approved"
CHECKS = {
    "mission-receipt-proof.yml": "V6 mission receipt proof",
    "stap001-replay.yml": "V6 STAP-001 migration",
    "workgraph-v2-rehearsal.yml": "workgraph-v2-rehearsal",
    "release-canary-proof.yml": "V6 release canary policy",
}

def reject(reason):
    raise ValueError(reason)

def target_for(ref, head):
    if ref.startswith(PREFIX):
        return BASE, LABEL
    if ref == DOCS_PREFIX + head and re.fullmatch(r"[0-9a-f]{40}", head):
        return "main", DOCS_LABEL
    reject("not an allowed source branch")

def verify_main_protection(rules):
    if not any(r.get("type") == "pull_request" for r in rules):
        reject("main has no active PR requirement")
    expected = {"Mission receipt proof", "STAP-001 reproducible migration",
                "WorkGraph V2 PostgreSQL 17", "Release canary policy"}
    for r in rules:
        if r.get("type") != "required_status_checks":
            continue
        p = r.get("parameters") or {}
        pinned = {c.get("context") for c in p.get("required_status_checks", []) if c.get("integration_id") == 15368}
        if expected <= pinned and p.get("strict_required_status_checks_policy") is True:
            return True
    reject("main CI is not strictly enforced by GitHub Actions")

def approve(event, pr, files, checks, rules=()):
    """Return stable, exact-head proof from trusted GitHub API responses."""
    number = pr.get("number")
    h, b = pr.get("head", {}), pr.get("base", {})
    actor = event.get("sender", {}).get("login")
    head = h.get("sha", "")
    if actor != REPO.split("/")[0] or event.get("action") != "labeled":
        reject("canary must be labeled by owner")
    ref = h.get("ref") or ""
    expected_base, label = target_for(ref, head)
    if event.get("label", {}).get("name") != label or not any(x.get("name") == label for x in pr.get("labels", [])):
        reject("canary approval label absent")
    event_pr = event.get("pull_request", {})
    if number != event_pr.get("number") or head != event_pr.get("head", {}).get("sha"):
        reject("PR or approved revision changed")
    if pr.get("draft") or pr.get("state") != "open" or pr.get("mergeable") is not True:
        reject("PR not ready")
    if (h.get("repo") or {}).get("full_name") != REPO or (b.get("repo") or {}).get("full_name") != REPO:
        reject("wrong repository")
    if b.get("ref") != expected_base or not re.fullmatch(r"[0-9a-f]{40}", head) or not re.fullmatch(r"[0-9a-f]{40}", b.get("sha", "")):
        reject("wrong target, source or revision")
    if expected_base == BASE:
        if pr.get("changed_files") != 1 or len(files) != 1 or files[0].get("filename") != CANARY_FILE or files[0].get("status") != "added":
            reject("pilot may only add its inert canary file")
    else:
        verify_main_protection(rules)
        if not 1 <= len(files) <= 3 or pr.get("changed_files") != len(files):
            reject("unexpected docs file count")
        for c in files:
            if (c.get("status") not in ("added", "modified") or c.get("previous_filename") or
                not re.fullmatch(r"docs/operations/[a-z0-9][a-z0-9-]{0,63}\.md", c.get("filename") or "")):
                reject("only static operations docs can merge through this lane")
    proof = {}
    for file, name in CHECKS.items():
        candidates = [r for r in checks.get(file, []) if r.get("head_sha") == head and r.get("name") == name and r.get("event") == "pull_request" and r.get("head_branch") == ref and (r.get("head_repository") or {}).get("full_name") == REPO]
        if not candidates:
            reject("missing trusted check")
        newest = max(candidates, key=lambda r: (r.get("run_number", 0), r.get("run_attempt", 0), r.get("id", 0)))
        if newest.get("conclusion") != "success" or newest.get("status") != "completed":
            reject("latest run is not successful")
        proof[name] = newest["id"]
    return {"schema": "aspace.v6.release-canary.v1" if expected_base == BASE else "aspace.v6.release-docs.v1",
            "repo": REPO, "number": number, "base_ref": expected_base,
            "head_sha": head, "base_sha": b["sha"], "approval_actor": actor, "checks": proof}

def api(path, method="GET", body=None):
    root = "https://api.github.com/repos/" + REPO
    data = json.dumps(body).encode() if body is not None else None
    req = Request(root+path, data=data, method=method, headers={
        "Authorization": "Bearer "+os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Aspace-V6-Release-Canary",
        "Content-Type": "application/json",
    })
    with urlopen(req, timeout=15) as res:
        return json.load(res)

def prepare(event):
    if os.environ.get("GITHUB_REPOSITORY") != REPO:
        reject("repository mismatch")
    number = event.get("pull_request", {}).get("number")
    if type(number) is not int or number < 1:
        reject("invalid PR number")
    pr = api(f"/pulls/{number}")
    # Check the same target in both preparation and the step before merge.
    base, _ = target_for(pr["head"]["ref"], pr["head"]["sha"])
    if pr.get("base", {}).get("ref") != base:
        reject("target mismatch")
    rules = api("/rules/branches/main") if base == "main" else ()
    files = api(f"/pulls/{number}/files?per_page=4")
    parameters = urlencode({"head_sha": pr["head"]["sha"], "event": "pull_request", "per_page": 20})
    checks = {wf: api(f"/actions/workflows/{wf}/runs?{parameters}")["workflow_runs"] for wf in CHECKS}
    return approve(event, pr, files, checks, rules)

def trigger_event(raw):
    run_info = raw.get("workflow_run") or {}
    ref = run_info.get("head_branch") or ""
    head = run_info.get("head_sha") or ""
    if (raw.get("action") != "completed" or run_info.get("event") != "pull_request" or
        run_info.get("conclusion") != "success" or
        not re.fullmatch(r"[a-f0-9]{40}", head) or
        (run_info.get("head_repository") or {}).get("full_name") != REPO):
        reject("not an eligible source workflow")
    target, label = target_for(ref, head)
    prs = api("/pulls?" + urlencode({"base": target, "state": "open", "head": REPO.split("/")[0]+":"+ref}))
    targets = [pr for pr in prs if pr.get("head", {}).get("sha") == head]
    if len(targets) != 1:
        reject("no open unique matching canary")
    number = targets[0]["number"]
    relevant = [e for e in api(f"/issues/{number}/events?per_page=100")
                if e.get("event") in ("labeled","unlabeled") and (e.get("label") or {}).get("name") == label]
    last = max(relevant, key=lambda e: e["id"], default={})
    if last.get("event") != "labeled":
        reject("canary was not approved")
    return {"action":"labeled","sender":last.get("actor") or {},"label":{"name":label},
            "pull_request":{"number":number,"head":{"sha":head}}}

def run(mode):
    raw = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    try:
        receipt = prepare(trigger_event(raw))
    except ValueError as error:
        if mode == "prepare":
            print("Hold:", error)
            return
        raise
    payload = (json.dumps(receipt, sort_keys=True, separators=(",", ":"))+"\n").encode()
    artifact = Path("v6-premerge-receipt.json")
    if mode == "prepare":
        artifact.write_bytes(payload)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write("prepared=true\n")
        print("Receipt SHA-256:", hashlib.sha256(payload).hexdigest())
    elif mode == "merge":
        if artifact.read_bytes() != payload:
            reject("pre-merge receipt no longer matches current GitHub facts")
        result = api(f"/pulls/{receipt['number']}/merge", "PUT",
                     {"sha": receipt["head_sha"], "merge_method": "squash",
                      "commit_title": ("W01-M01: automated merge of isolated canary" if receipt["base_ref"] == BASE else "docs(v6): release owner-approved operations notes")})
        if result.get("merged") is not True or not re.fullmatch(r"[a-f0-9]{40}", result.get("sha") or ""):
            reject("GitHub did not confirm merge")
        Path("v6-postmerge-receipt.json").write_text(json.dumps({**receipt, "merge_sha": result["sha"], "premerge_sha256": hashlib.sha256(payload).hexdigest()},sort_keys=True)+"\n",encoding="utf-8")
    else:
        reject("unknown operation")

class CanaryPolicy(unittest.TestCase):
    def setUp(self):
        self.head, self.base = "a"*40, "b"*40
        ref = PREFIX+"fixture"
        self.event = {"action":"labeled","sender":{"login":"Amdkn"},"label":{"name":LABEL},"pull_request":{"number":9,"head":{"sha":self.head}}}
        self.pr = {"number":9,"changed_files":1,"draft":False,"mergeable":True,"state":"open","labels":[{"name":LABEL}],"base":{"ref":BASE,"sha":self.base,"repo":{"full_name":REPO}},"head":{"ref":ref,"sha":self.head,"repo":{"full_name":REPO}}}
        self.files=[{"filename":CANARY_FILE,"status":"added"}]
        self.checks={w:[{"id":i,"head_sha":self.head,"name":n,"conclusion":"success","status":"completed","event":"pull_request","head_branch":ref,"head_repository":{"full_name":REPO}}] for i,(w,n) in enumerate(CHECKS.items(),1)}
    def proof(self):
        return approve(self.event,self.pr,self.files,self.checks)
    def test_accepts_exact_success(self):
        self.assertEqual(self.proof()["head_sha"],self.head)
    def test_canary_never_merges_main(self):
        self.pr["base"]["ref"]="main"
        with self.assertRaises(ValueError): self.proof()
    def docs_fixture(self):
        ref = DOCS_PREFIX + self.head
        self.pr["head"]["ref"] = ref
        self.pr["base"]["ref"] = "main"
        self.pr["labels"] = [{"name":DOCS_LABEL}]
        self.event["label"]["name"] = DOCS_LABEL
        self.files[0]["filename"] = "docs/operations/release-proof.md"
        for rows in self.checks.values():
            rows[0]["head_branch"] = ref
        rules = [{"type":"pull_request"},{"type":"required_status_checks","parameters":{
            "strict_required_status_checks_policy": True,
            "required_status_checks":[{"context":n,"integration_id":15368} for n in
               ("Mission receipt proof","STAP-001 reproducible migration","WorkGraph V2 PostgreSQL 17","Release canary policy")],
        }}]
        return rules
    def test_accepts_only_approved_exact_docs_on_protected_main(self):
        rules = self.docs_fixture()
        self.assertEqual(approve(self.event,self.pr,self.files,self.checks,rules)["base_ref"],"main")
        with self.assertRaises(ValueError): approve(self.event,self.pr,self.files,self.checks,[])
        self.files[0]["filename"] = "api/health.js"
        with self.assertRaises(ValueError): approve(self.event,self.pr,self.files,self.checks,rules)
    def test_moved_docs_branch_needs_a_new_admission(self):
        self.docs_fixture()
        self.pr["head"]["sha"] = "e"*40
        with self.assertRaises(ValueError): self.proof()
    def test_denies_fork(self):
        self.pr["head"]["repo"]["full_name"]="Fork/test"
        with self.assertRaises(ValueError): self.proof()
    def test_denies_moved_head(self):
        self.pr["head"]["sha"]="c"*40
        with self.assertRaises(ValueError): self.proof()
    def test_denies_unapproved(self):
        self.event["sender"]["login"]="other"
        with self.assertRaises(ValueError): self.proof()
    def test_denies_removed_label(self):
        self.pr["labels"]=[]
        with self.assertRaises(ValueError): self.proof()
    def test_denies_workflow_change(self):
        self.files[0]["filename"]=".github/workflows/change.yml"
        with self.assertRaises(ValueError): self.proof()
    def test_denies_stale_check(self):
        self.checks[next(iter(CHECKS))][0]["head_sha"]="d"*40
        with self.assertRaises(ValueError): self.proof()
    def test_denies_failed_rerun(self):
        rows=self.checks[next(iter(CHECKS))]
        rows.append({**rows[0],"run_attempt":2,"conclusion":"failure"})
        with self.assertRaises(ValueError): self.proof()
    def test_denies_pending_rerun(self):
        rows=self.checks[next(iter(CHECKS))]
        rows.append({**rows[0],"run_attempt":2,"status":"in_progress","conclusion":None})
        with self.assertRaises(ValueError): self.proof()

if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]],verbosity=2)
    else:
        run(sys.argv[1])
