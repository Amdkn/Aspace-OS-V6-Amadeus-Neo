"""V6 release-engine canary. This pilot cannot merge main."""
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
CHECKS = {
    "mission-receipt-proof.yml": "V6 mission receipt proof",
    "stap001-replay.yml": "V6 STAP-001 migration",
    "workgraph-v2-rehearsal.yml": "workgraph-v2-rehearsal",
    "release-canary-proof.yml": "V6 release canary policy",
}

def reject(reason):
    raise ValueError(reason)

def approve(event, pr, files, checks):
    """Return stable, exact-head proof from trusted GitHub API responses."""
    number = pr.get("number")
    h, b = pr.get("head", {}), pr.get("base", {})
    actor = event.get("sender", {}).get("login")
    head = h.get("sha", "")
    if actor != REPO.split("/")[0] or event.get("action") != "labeled":
        reject("canary must be labeled by owner")
    if event.get("label", {}).get("name") != LABEL or not any(x.get("name") == LABEL for x in pr.get("labels", [])):
        reject("canary approval label absent")
    event_pr = event.get("pull_request", {})
    if number != event_pr.get("number") or head != event_pr.get("head", {}).get("sha"):
        reject("PR or approved revision changed")
    if pr.get("draft") or pr.get("state") != "open" or pr.get("mergeable") is not True:
        reject("PR not ready")
    ref = h.get("ref") or ""
    if (h.get("repo") or {}).get("full_name") != REPO or (b.get("repo") or {}).get("full_name") != REPO:
        reject("wrong repository")
    if b.get("ref") != BASE or not ref.startswith(PREFIX) or not re.fullmatch(r"[0-9a-f]{40}", head) or not re.fullmatch(r"[0-9a-f]{40}", b.get("sha", "")):
        reject("wrong target, source or revision")
    if pr.get("changed_files") != 1 or len(files) != 1 or files[0].get("filename") != CANARY_FILE or files[0].get("status") != "added":
        reject("pilot may only add its inert canary file")
    proof = {}
    for file, name in CHECKS.items():
        candidates = [r for r in checks.get(file, []) if r.get("head_sha") == head and r.get("name") == name and r.get("event") == "pull_request" and r.get("head_branch") == ref and (r.get("head_repository") or {}).get("full_name") == REPO]
        if not candidates:
            reject("missing trusted check")
        newest = max(candidates, key=lambda r: (r.get("run_number", 0), r.get("run_attempt", 0), r.get("id", 0)))
        if newest.get("conclusion") != "success" or newest.get("status") != "completed":
            reject("latest run is not successful")
        proof[name] = newest["id"]
    return {"schema": "aspace.v6.release-canary.v1", "repo": REPO, "number": number,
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
    # Enforce endpoint scope even if requested from an unexpected event.
    if pr.get("base", {}).get("ref") != BASE:
        reject("not the canary branch")
    files = api(f"/pulls/{number}/files?per_page=2")
    parameters = urlencode({"head_sha": pr["head"]["sha"], "event": "pull_request", "per_page": 20})
    checks = {wf: api(f"/actions/workflows/{wf}/runs?{parameters}")["workflow_runs"] for wf in CHECKS}
    return approve(event, pr, files, checks)

def trigger_event(raw):
    run_info = raw.get("workflow_run") or {}
    ref = run_info.get("head_branch") or ""
    head = run_info.get("head_sha") or ""
    if (raw.get("action") != "completed" or run_info.get("event") != "pull_request" or
        run_info.get("conclusion") != "success" or not ref.startswith(PREFIX) or
        not re.fullmatch(r"[a-f0-9]{40}", head) or
        (run_info.get("head_repository") or {}).get("full_name") != REPO):
        reject("not an eligible source workflow")
    prs = api("/pulls?" + urlencode({"base": BASE, "state": "open", "head": REPO.split("/")[0]+":"+ref}))
    targets = [pr for pr in prs if pr.get("head", {}).get("sha") == head]
    if len(targets) != 1:
        reject("no open unique matching canary")
    number = targets[0]["number"]
    relevant = [e for e in api(f"/issues/{number}/events?per_page=100")
                if e.get("event") in ("labeled","unlabeled") and (e.get("label") or {}).get("name") == LABEL]
    last = max(relevant, key=lambda e: e["id"], default={})
    if last.get("event") != "labeled":
        reject("canary was not approved")
    return {"action":"labeled","sender":last.get("actor") or {},"label":{"name":LABEL},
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
                      "commit_title": "W01-M01: automated merge of isolated canary"})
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
    def test_never_merges_main(self):
        self.pr["base"]["ref"]="main"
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
