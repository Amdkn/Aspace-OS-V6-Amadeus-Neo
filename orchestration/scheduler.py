"""W08-M02: split a batch of jobs across engines without exceeding any quota.

Quotas per engine: rpm (requests per minute), tpm (tokens per minute), rpd (requests per day,
minus what was already used today). None means no limit. Each job has an estimated token count
and the engines it may run on. The plan assigns each job an engine and a minute slot; a job that
fits nowhere today is reported 'deferred', never forced over a limit.
Greedy: big jobs first, cheapest remote engine with room first, local last unless it is the only fit.
Usage: python3 orchestration/scheduler.py engines.json jobs.json > plan.json
"""
import json, sys
from collections import defaultdict

def plan(engines, jobs, horizon_minutes=24 * 60):
    eng = {e["id"]: e for e in engines}
    day_left = {e["id"]: (None if e["rpd"] is None else e["rpd"] - e.get("used_today", 0)) for e in engines}
    req = defaultdict(int); tok = defaultdict(int)  # (engine, minute) -> usage
    order = sorted(jobs, key=lambda j: -j["tokens"])
    out = []
    for j in order:
        placed = None
        prefs = sorted(j["engines"], key=lambda e: (eng[e]["rpd"] is None, -(day_left[e] or 0)))
        for e in prefs:
            q = eng[e]
            if day_left[e] is not None and day_left[e] <= 0:
                continue
            if q["tpm"] is not None and j["tokens"] > q["tpm"]:
                continue
            for m in range(horizon_minutes):
                if q["rpm"] is not None and req[(e, m)] + 1 > q["rpm"]:
                    continue
                if q["tpm"] is not None and tok[(e, m)] + j["tokens"] > q["tpm"]:
                    continue
                placed = (e, m); break
            if placed:
                break
        if not placed:
            out.append({"job": j["id"], "status": "deferred", "reason": "no engine has quota left today"}); continue
        e, m = placed
        req[(e, m)] += 1; tok[(e, m)] += j["tokens"]
        if day_left[e] is not None:
            day_left[e] -= 1
        out.append({"job": j["id"], "status": "scheduled", "engine": e, "minute": m, "tokens": j["tokens"]})
    return out

def check(engines, assignments):
    """Independent re-count of every quota; returns the list of violations (empty means none)."""
    eng = {e["id"]: e for e in engines}; v = []
    per_min = defaultdict(lambda: [0, 0]); per_day = defaultdict(int)
    for a in assignments:
        if a["status"] != "scheduled":
            continue
        per_min[(a["engine"], a["minute"])][0] += 1; per_min[(a["engine"], a["minute"])][1] += a["tokens"]
        per_day[a["engine"]] += 1
    for (e, m), (r, t) in per_min.items():
        if eng[e]["rpm"] is not None and r > eng[e]["rpm"]: v.append(f"{e} minute {m}: {r} requests > rpm {eng[e]['rpm']}")
        if eng[e]["tpm"] is not None and t > eng[e]["tpm"]: v.append(f"{e} minute {m}: {t} tokens > tpm {eng[e]['tpm']}")
    for e, n in per_day.items():
        if eng[e]["rpd"] is not None and n + eng[e].get("used_today", 0) > eng[e]["rpd"]: v.append(f"{e}: {n} requests today > rpd {eng[e]['rpd']}")
    return v

if __name__ == "__main__":
    engines = json.load(open(sys.argv[1]))["engines"]; jobs = json.load(open(sys.argv[2]))["jobs"]
    a = plan(engines, jobs)
    json.dump({"assignments": a, "violations": check(engines, a)}, sys.stdout, indent=1); sys.stdout.write("\n")
