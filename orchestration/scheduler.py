"""W08-M02 : ordonnanceur de lots qui répartit le travail selon les quotas (ADR 0011).

Règles appliquées (ADR 0011, « le local d'abord ») :
- Trois paliers : `local`, `distant` (gratuit, quotas de engines_w08.json), `frontiere`.
  Le palier d'un moteur vient du champ `tier` ; à défaut, `local` pour l'id "local", sinon `distant`.
- Toute tâche va d'abord au palier local, tant qu'il reste de la capacité dans l'horizon.
- On ne monte d'un palier que sur un motif mesuré :
    * débordement : la capacité locale est épuisée dans l'horizon pour cette tâche ;
    * classe de tâche hors local : la tâche porte `requires_remote: true` et une `classe`.
- On ne monte jamais sur un refus : une tâche marquée `refus: true` reste non attribuée.
- Une tâche `private: true` ne quitte jamais le palier local ; sans place locale elle attend.
- Aucun quota n'est dépassé : rpm / tpm (par minute), rpd / tpd (par jour, moins `used_today`
  et `tokens_today`). null ou absent = pas de limite.
- Si la capacité totale manque, la tâche reste « unassigned » avec un motif explicite, jamais
  forcée au-delà d'une limite.
- Sortie déterministe : l'ordre de traitement ne dépend que du contenu, pas de l'ordre d'entrée.

Bibliothèque standard uniquement, exécutable avec `python3 -I`.
Usage : python3 -I orchestration/scheduler.py engines.json jobs.json > plan.json
"""
import json
import sys
from collections import defaultdict

TIERS = ("local", "distant", "frontiere")
MOTIF_LOCAL = "local d'abord (ADR 0011)"
MOTIF_DEBORDEMENT = "débordement mesuré : capacité locale épuisée dans l'horizon"


def tier_of(engine):
    """Palier d'un moteur : champ `tier`, sinon déduit de l'id."""
    t = engine.get("tier") or ("local" if engine["id"] == "local" else "distant")
    if t not in TIERS:
        raise ValueError(f"palier inconnu pour {engine['id']}: {t}")
    return t


def _lim(engine, key):
    return engine.get(key)


def _job_sort_key(job):
    # Les tâches privées passent d'abord (elles n'ont que le local), puis les plus grosses,
    # puis l'id pour départager : le résultat ne dépend pas de l'ordre d'entrée.
    return (0 if job.get("private") else 1, -job["tokens"], job["id"])


def plan(engines, jobs, horizon_minutes=24 * 60):
    eng = {e["id"]: e for e in engines}
    tiers = {e["id"]: tier_of(e) for e in engines}
    day_req = {e["id"]: (None if _lim(e, "rpd") is None else e["rpd"] - e.get("used_today", 0)) for e in engines}
    day_tok = {e["id"]: (None if _lim(e, "tpd") is None else e["tpd"] - e.get("tokens_today", 0)) for e in engines}
    req = defaultdict(int)
    tok = defaultdict(int)  # (moteur, minute) -> consommation
    next_min = defaultdict(int)  # première minute encore possiblement libre, par moteur (accélération)
    out = []

    def fits_static(e, j):
        q = eng[e]
        if day_req[e] is not None and day_req[e] <= 0:
            return False
        if day_tok[e] is not None and j["tokens"] > day_tok[e]:
            return False
        if q.get("tpm") is not None and j["tokens"] > q["tpm"]:
            return False
        return True

    def first_minute(e, j):
        q = eng[e]
        for m in range(next_min[e], horizon_minutes):
            if q.get("rpm") is not None and req[(e, m)] + 1 > q["rpm"]:
                continue
            if q.get("tpm") is not None and tok[(e, m)] + j["tokens"] > q["tpm"]:
                continue
            return m
        return None

    def try_place(cands, j):
        for e in cands:
            if not fits_static(e, j):
                continue
            m = first_minute(e, j)
            if m is not None:
                return e, m
        return None

    def order_in_tier(ids):
        # Dans un palier : le moteur au plus grand reste journalier d'abord (illimité en tête), puis l'id.
        return sorted(ids, key=lambda e: (day_req[e] is not None, -(day_req[e] or 0), e))

    def commit(j, e, m, motif):
        req[(e, m)] += 1
        tok[(e, m)] += j["tokens"]
        if day_req[e] is not None:
            day_req[e] -= 1
        if day_tok[e] is not None:
            day_tok[e] -= j["tokens"]
        q = eng[e]
        # Avance le curseur tant que la minute courante est pleine en requêtes.
        while next_min[e] < horizon_minutes and q.get("rpm") is not None and req[(e, next_min[e])] >= q["rpm"]:
            next_min[e] += 1
        out.append({"job": j["id"], "status": "scheduled", "engine": e, "tier": tiers[e],
                    "minute": m, "tokens": j["tokens"], "motif": motif})

    def unassigned(j, reason):
        out.append({"job": j["id"], "status": "unassigned", "tokens": j["tokens"], "reason": reason})

    for j in sorted(jobs, key=_job_sort_key):
        allowed = [e for e in j.get("engines", list(eng)) if e in eng]
        by_tier = {t: [e for e in allowed if tiers[e] == t] for t in TIERS}
        private = bool(j.get("private"))
        needs_remote = bool(j.get("requires_remote"))

        if j.get("refus"):
            unassigned(j, "refus : aucune escalade sur refus (ADR 0011), tâche à arbitrer (ADR 0008)")
            continue
        if private and needs_remote:
            unassigned(j, "tâche privée d'une classe hors local : elle ne quitte pas le local, elle attend (ADR 0011)")
            continue

        if not needs_remote:
            placed = try_place(order_in_tier(by_tier["local"]), j)
            if placed:
                commit(j, *placed, MOTIF_LOCAL)
                continue
            if private:
                unassigned(j, "tâche privée : capacité locale insuffisante dans l'horizon, aucune escalade permise (ADR 0011)")
                continue

        motif = (f"classe hors local : {j.get('classe', 'non précisée')}" if needs_remote else MOTIF_DEBORDEMENT)
        placed = None
        for t in ("distant", "frontiere"):
            placed = try_place(order_in_tier(by_tier[t]), j)
            if placed:
                break
        if placed:
            commit(j, *placed, motif)
        else:
            unassigned(j, "capacité totale insuffisante : aucun moteur autorisé n'a de quota dans l'horizon")
    return out


def check(engines, assignments, jobs=None):
    """Recomptage indépendant des quotas ; renvoie la liste des violations (vide = aucune).
    Si `jobs` est fourni, vérifie aussi qu'aucune tâche privée n'a quitté le palier local."""
    eng = {e["id"]: e for e in engines}
    v = []
    per_min = defaultdict(lambda: [0, 0])
    per_day = defaultdict(lambda: [0, 0])
    for a in assignments:
        if a["status"] != "scheduled":
            continue
        k = (a["engine"], a["minute"])
        per_min[k][0] += 1
        per_min[k][1] += a["tokens"]
        per_day[a["engine"]][0] += 1
        per_day[a["engine"]][1] += a["tokens"]
    for (e, m), (r, t) in sorted(per_min.items()):
        q = eng[e]
        if q.get("rpm") is not None and r > q["rpm"]:
            v.append(f"{e} minute {m}: {r} requêtes > rpm {q['rpm']}")
        if q.get("tpm") is not None and t > q["tpm"]:
            v.append(f"{e} minute {m}: {t} jetons > tpm {q['tpm']}")
    for e, (n, t) in sorted(per_day.items()):
        q = eng[e]
        if q.get("rpd") is not None and n + q.get("used_today", 0) > q["rpd"]:
            v.append(f"{e}: {n} requêtes aujourd'hui > rpd {q['rpd']}")
        if q.get("tpd") is not None and t + q.get("tokens_today", 0) > q["tpd"]:
            v.append(f"{e}: {t} jetons aujourd'hui > tpd {q['tpd']}")
    if jobs is not None:
        private = {j["id"] for j in jobs if j.get("private")}
        for a in assignments:
            if a["status"] == "scheduled" and a["job"] in private and tier_of(eng[a["engine"]]) != "local":
                v.append(f"{a['job']}: tâche privée placée hors local sur {a['engine']}")
    return v


def usage(engines, assignments, horizon_minutes):
    """Quota consommé contre quota disponible, par moteur (pour la preuve)."""
    out = {}
    for e in engines:
        mine = [a for a in assignments if a["status"] == "scheduled" and a["engine"] == e["id"]]
        per_min = defaultdict(lambda: [0, 0])
        for a in mine:
            per_min[a["minute"]][0] += 1
            per_min[a["minute"]][1] += a["tokens"]
        out[e["id"]] = {
            "tier": tier_of(e),
            "jobs": sorted(a["job"] for a in mine),
            "requests_used": len(mine),
            "requests_available_today": None if e.get("rpd") is None else e["rpd"] - e.get("used_today", 0),
            "tokens_used": sum(a["tokens"] for a in mine),
            "peak_requests_per_minute": max((r for r, _ in per_min.values()), default=0),
            "rpm": e.get("rpm"),
            "peak_tokens_per_minute": max((t for _, t in per_min.values()), default=0),
            "tpm": e.get("tpm"),
            "horizon_minutes": horizon_minutes,
        }
    return out


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        engines = json.load(f)["engines"]
    with open(sys.argv[2], encoding="utf-8") as f:
        jobs = json.load(f)["jobs"]
    a = plan(engines, jobs)
    json.dump({"assignments": a, "violations": check(engines, a, jobs)}, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
