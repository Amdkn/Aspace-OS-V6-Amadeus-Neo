"""Preuve W08-M02 : un lot de test est réparti sur au moins deux moteurs sans dépassement de quota,
selon l'ADR 0011 (local d'abord, privé jamais hors local, débordement explicite).

Lot synthétique uniquement : aucune donnée privée réelle, les tâches « privées » sont des drapeaux.
Exécution : python3 -I orchestration/tests/test_scheduler.py
Régénérer la preuve : python3 -I orchestration/tests/test_scheduler.py --write-evidence
Sans ce drapeau, le test vérifie que la preuve versionnée est identique au calcul (déterminisme).
"""
import copy
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import scheduler  # noqa: E402

EVIDENCE = os.path.join(ROOT, "results", "2026-12-13-w08-m02-batch.json")
HORIZON = 30  # minutes

with open(os.path.join(ROOT, "engines_w08.json"), encoding="utf-8") as f:
    REAL_ENGINES = json.load(f)["engines"]
REMOTE = [e["id"] for e in REAL_ENGINES if scheduler.tier_of(e) != "local"]
GEMINI = ["gemini-3-flash", "gemini-2.5-flash-lite"]


def test_engines():
    """Moteurs réels de engines_w08.json ; seule la capacité locale est simulée (finie) pour le test,
    afin de pouvoir mesurer un débordement. Valeurs synthétiques, pas une mesure de la machine."""
    engines = copy.deepcopy(REAL_ENGINES)
    for e in engines:
        if e["id"] == "local":
            e["rpm"], e["tpm"] = 2, 8000
            e["note"] = "capacité locale simulée pour le test W08-M02 (2 req/min, 8000 jetons/min)"
    return engines


def test_batch():
    """Lot synthétique de 147 tâches."""
    jobs = []
    # 12 tâches privées petites : doivent rester en local.
    jobs += [{"id": f"p{i:02d}", "tokens": 1500, "private": True} for i in range(12)]
    # 80 extractions possibles partout : le local d'abord, le reste déborde vers le distant.
    jobs += [{"id": f"x{i:02d}", "tokens": 1200} for i in range(80)]
    # 45 tâches à contexte long, classe que le local ne sait pas faire : distant Gemini seulement.
    # 40 requêtes/jour sur les deux moteurs Gemini : 5 restent non attribuées (capacité totale).
    jobs += [{"id": f"l{i:02d}", "tokens": 60000, "requires_remote": True, "classe": "contexte_long",
              "engines": GEMINI} for i in range(45)]
    # 2 tâches privées trop grosses pour le local : elles attendent, jamais d'escalade.
    jobs += [{"id": f"pb{i}", "tokens": 400000, "private": True} for i in range(2)]
    # 1 tâche privée d'une classe hors local : elle attend.
    jobs += [{"id": "pr0", "tokens": 50000, "private": True, "requires_remote": True, "classe": "contexte_long"}]
    # 1 tâche refusée : aucune escalade sur refus.
    jobs += [{"id": "r0", "tokens": 1000, "refus": True}]
    # 6 tâches possibles partout, pour remplir la frange.
    jobs += [{"id": f"y{i}", "tokens": 900} for i in range(6)]
    return jobs


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def local_has_room(engines, assignments, job):
    """Recomptage indépendant : le moteur local avait-il une minute libre pour cette tâche ?"""
    loc = next(e for e in engines if e["id"] == "local")
    if loc.get("tpm") is not None and job["tokens"] > loc["tpm"]:
        return False
    used = {}
    for a in assignments:
        if a["status"] == "scheduled" and a["engine"] == "local":
            r, t = used.get(a["minute"], (0, 0))
            used[a["minute"]] = (r + 1, t + a["tokens"])
    for m in range(HORIZON):
        r, t = used.get(m, (0, 0))
        if (loc.get("rpm") is None or r + 1 <= loc["rpm"]) and (loc.get("tpm") is None or t + job["tokens"] <= loc["tpm"]):
            return True
    return False


def main():
    engines = test_engines()
    jobs = test_batch()
    by_id = {j["id"]: j for j in jobs}
    a = scheduler.plan(engines, jobs, horizon_minutes=HORIZON)
    sched = [x for x in a if x["status"] == "scheduled"]
    unas = {x["job"]: x for x in a if x["status"] == "unassigned"}
    assert len(a) == len(jobs) and {x["job"] for x in a} == set(by_id), "chaque tâche a exactement une issue"

    # (a) au moins deux moteurs utilisés.
    used = sorted({x["engine"] for x in sched})
    assert len(used) >= 2, used

    # (b) aucun quota dépassé (recomptage indépendant), et le vérificateur attrape bien un dépassement.
    v = scheduler.check(engines, a, jobs)
    assert not v, v
    bad = [{"job": f"z{i}", "status": "scheduled", "engine": "gemini-3-flash", "minute": 0, "tokens": 10} for i in range(6)]
    assert scheduler.check(engines, bad), "le vérificateur a manqué un dépassement rpm"
    bad_day = [{"job": f"z{i}", "status": "scheduled", "engine": "gemini-3-flash", "minute": i, "tokens": 10} for i in range(21)]
    assert scheduler.check(engines, bad_day), "le vérificateur a manqué un dépassement rpd"

    # (c) les tâches privées restent en local, ou attendent ; jamais hors local.
    for x in sched:
        if by_id[x["job"]].get("private"):
            assert x["tier"] == "local", x
    assert all(x["engine"] == "local" for x in sched if x["job"].startswith("p")), "privé hors local"
    for jid in ("pb0", "pb1", "pr0"):
        assert jid in unas and "privée" in unas[jid]["reason"], unas.get(jid)
    leak = [{"job": "p00", "status": "scheduled", "engine": "gemma-4-31b", "minute": 0, "tokens": 1500}]
    assert scheduler.check(engines, leak, jobs), "le vérificateur a manqué une fuite de tâche privée"

    # (d) local d'abord : toute tâche possible en local et placée en distant l'a été parce que
    # le local n'avait plus de place dans l'horizon ; le motif l'indique.
    remote_eligible = [x for x in sched if x["tier"] != "local" and not by_id[x["job"]].get("requires_remote")]
    assert remote_eligible, "le lot doit mesurer un débordement"
    for x in remote_eligible:
        assert not local_has_room(engines, a, by_id[x["job"]]), f"{x['job']} aurait tenu en local"
        assert x["motif"] == scheduler.MOTIF_DEBORDEMENT, x
    assert any(x["engine"] == "local" for x in sched if x["job"].startswith("x")), "le local doit recevoir des extractions"
    # Avec la configuration réelle (local sans limite), une tâche possible en local y est placée.
    small = [{"id": f"s{i}", "tokens": 1200} for i in range(10)]
    real = scheduler.plan(REAL_ENGINES, small)
    assert all(x["status"] == "scheduled" and x["engine"] == "local" for x in real), real
    # Une classe hors local monte en distant avec un motif explicite.
    assert all(x["tier"] == "distant" and x["motif"].startswith("classe hors local") for x in sched if x["job"].startswith("l"))

    # (e) capacité totale insuffisante : non attribuée avec motif, jamais forcée.
    over = sorted(j for j in unas if j.startswith("l"))
    assert len(over) == 5, over
    assert all("capacité totale insuffisante" in unas[j]["reason"] for j in over)
    assert "r0" in unas and "refus" in unas["r0"]["reason"]
    assert all(x.get("reason") for x in unas.values())

    # Déterminisme : même résultat sur un second passage et sur une entrée mélangée.
    shuffled = list(jobs)
    random.Random(20261213).shuffle(shuffled)
    key = lambda rows: sorted(canonical(r) for r in rows)  # noqa: E731
    assert key(a) == key(scheduler.plan(engines, jobs, horizon_minutes=HORIZON))
    assert key(a) == key(scheduler.plan(engines, shuffled, horizon_minutes=HORIZON))

    # Preuve.
    input_obj = {"engines": engines, "jobs": jobs, "horizon_minutes": HORIZON}
    evidence = {
        "mission": "V6-W08-M02",
        "titre": "Ordonnanceur de lots qui répartit le travail selon les quotas",
        "decision": "ADR 0011 : local d'abord ; distant sur débordement mesuré ou classe hors local ; privé jamais hors local",
        "lot": "synthétique, aucune donnée privée",
        "input_sha256": hashlib.sha256(canonical(input_obj)).hexdigest(),
        "input_summary": {
            "jobs": len(jobs),
            "private": sum(1 for j in jobs if j.get("private")),
            "requires_remote": sum(1 for j in jobs if j.get("requires_remote")),
            "refus": sum(1 for j in jobs if j.get("refus")),
            "tokens_total": sum(j["tokens"] for j in jobs),
            "horizon_minutes": HORIZON,
            "engines": [{k: e.get(k) for k in ("id", "tier", "rpm", "tpm", "rpd", "used_today")} for e in engines],
        },
        "result": {
            "scheduled": len(sched),
            "unassigned": len(unas),
            "engines_used": used,
            "violations": v,
        },
        "per_engine": scheduler.usage(engines, a, HORIZON),
        "unassigned": [{"job": j, "reason": unas[j]["reason"]} for j in sorted(unas)],
    }
    data = json.dumps(evidence, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if "--write-evidence" in sys.argv:
        os.makedirs(os.path.dirname(EVIDENCE), exist_ok=True)
        with open(EVIDENCE, "w", encoding="utf-8") as f:
            f.write(data)
    elif os.path.exists(EVIDENCE):
        with open(EVIDENCE, encoding="utf-8") as f:
            assert f.read() == data, "la preuve versionnée ne correspond plus au calcul"

    counts = {e: sum(1 for x in sched if x["engine"] == e) for e in used}
    print(f"{len(jobs)} tâches, {len(sched)} placées sur {len(used)} moteurs {counts}, "
          f"{len(unas)} non attribuées avec motif, 0 quota dépassé, input sha256 {evidence['input_sha256']}")
    print("OK W08-M02-SCHEDULER")


if __name__ == "__main__":
    main()
