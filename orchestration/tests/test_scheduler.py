"""W08-M02 proof: a test batch is spread over at least two engines with no quota exceeded."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import scheduler

engines = json.load(open(os.path.join(os.path.dirname(__file__), "..", "engines_w08.json")))["engines"]
remote = ["gemma-4-31b", "gemma-4-26b", "gemini-3-flash", "gemini-2.5-flash-lite"]
# 200 extraction jobs (small) that may run on any remote engine, 30 long-context jobs that only
# the large-context Gemini engines accept, 5 jobs too big for any remote engine (local only).
jobs = ([{"id": f"x{i}", "tokens": 1200, "engines": remote + ["local"]} for i in range(200)]
        + [{"id": f"l{i}", "tokens": 60000, "engines": ["gemini-3-flash", "gemini-2.5-flash-lite"]} for i in range(30)]
        + [{"id": f"b{i}", "tokens": 400000, "engines": remote + ["local"]} for i in range(5)])
a = scheduler.plan(engines, jobs)
v = scheduler.check(engines, a)
used = {x["engine"] for x in a if x["status"] == "scheduled"}
deferred = [x for x in a if x["status"] == "deferred"]
assert not v, v
assert len(used) >= 2, used
# 30 long jobs, 40 requests/day across the two Gemini engines: all fit; nothing else is deferred.
assert not deferred, deferred
assert all(x["engine"] == "local" for x in a if x["job"].startswith("b"))
# Re-check that the checker itself catches an overrun.
bad = [{"status": "scheduled", "engine": "gemini-3-flash", "minute": 0, "tokens": 10} for _ in range(6)]
assert scheduler.check(engines, bad), "checker missed an rpm overrun"
print(f"OK W08-M02 {len(jobs)} jobs over {len(used)} engines {sorted(used)}, 0 quota exceeded")
