"""Read one pinned public GitHub CI result for a disposable W09 mission."""
import hashlib
import json
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

SLUG = "Amdkn/Aspace-OS-V6-Amadeus-Neo"
REPO, PR, WORKFLOW, RUN, ATTEMPT, JOB, STEP = 1493262659, 17, 450668511, 48991941857, 1, 150688284133, 13
HEAD = "015dc6a4e69093278db23a9a90f97ead8ce85077"
PATH = ".github/workflows/workgraph-v2-rehearsal.yml"
STEP_NAME = "Rehearse additive SAGA-001 catalogue"
SCHEMA = "aspace.v6.public-workgraph-ci.v1"
RUN_PATH = f"/repos/{SLUG}/actions/runs/{RUN}"
FINISHED = {"status": "completed", "conclusion": "success"}


def require(record, fields):
    for key, expected in fields.items():
        if type(record.get(key)) is not type(expected) or record[key] != expected:
            raise ValueError(f"CI evidence rejected: {key}")


def verify(run, jobs):
    require(run, {"id": RUN, "run_attempt": ATTEMPT, "workflow_id": WORKFLOW,
                  "head_sha": HEAD, "path": PATH, "event": "pull_request", **FINISHED})
    require(run["repository"], {"id": REPO, "full_name": SLUG})
    if [pr["number"] for pr in run["pull_requests"]] != [PR]:
        raise ValueError("CI evidence rejected: pull request")
    if jobs.get("total_count") != 1 or len(jobs["jobs"]) != 1:
        raise ValueError("CI evidence rejected: job count")
    job = jobs["jobs"][0]
    require(job, {"id": JOB, "run_id": RUN, "run_attempt": ATTEMPT, "head_sha": HEAD,
                  "name": "WorkGraph V2 PostgreSQL 17", **FINISHED})
    step = [s for s in job["steps"] if s["number"] == STEP]
    if len(step) != 1:
        raise ValueError("CI evidence rejected: step identity")
    require(step[0], {"number": STEP, "name": STEP_NAME, **FINISHED})
    fields = [SCHEMA, REPO, PR, WORKFLOW, RUN, ATTEMPT, JOB, STEP, HEAD, "success"]
    proof = json.dumps(fields, separators=(",", ":")).encode("ascii")
    return {"fields": fields, "sha256": hashlib.sha256(proof).hexdigest()}


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read(path):
    req = Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json",
                                                            "User-Agent": "aspace-v6-W09-rehearsal"})
    with build_opener(NoRedirects()).open(req, timeout=8) as response:
        body = response.read(256_001)
        if len(body) > 256_000:
            raise ValueError("CI evidence response too large")
        return json.loads(body)


def main():
    global RUN, JOB, HEAD, RUN_PATH
    profiles = {(): (RUN, JOB, HEAD),
                ("--saga-projection",): (49023201388, 150789488530,
                                        "3a6a5c85857b8100290bde670356ea4163a5f93f")}
    profile = tuple(sys.argv[1:])
    if profile not in profiles:
        raise SystemExit("unknown pinned CI profile")
    RUN, JOB, HEAD = profiles[profile]
    RUN_PATH = f"/repos/{SLUG}/actions/runs/{RUN}"
    run = read(RUN_PATH)
    jobs = read(RUN_PATH + f"/attempts/{ATTEMPT}/jobs?per_page=20")
    result = verify(run, jobs)
    # Refuse missing/stale/wrong-repo evidence, even when the other fields remain green.
    variants = [
        ({**run, "head_sha": "f" * 40}, jobs),
        ({**run, "repository": {**run["repository"], "id": 1}}, jobs),
        ({**run, "run_attempt": 2}, jobs),
        ({**run, "pull_requests": [{"number": 3}]}, jobs),
        (run, {**jobs, "jobs": [{**jobs["jobs"][0], "steps": []}]}),
        (run, {**jobs, "jobs": [{**jobs["jobs"][0], "conclusion": "cancelled"}]}),
    ]
    for bad_run, bad_jobs in variants:
        try:
            verify(bad_run, bad_jobs)
        except ValueError:
            continue
        raise AssertionError("accepted altered CI metadata")
    print(json.dumps({**result, "altered_metadata_refused": len(variants)}))


if __name__ == "__main__":
    main()
