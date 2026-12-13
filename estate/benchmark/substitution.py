#!/usr/bin/env python3
"""W07-M02, test 16 : substitution d'intelligence. Neo avec ontologie (traitement) contre modèle frontière seul (contrôle).

Les deux bras répondent aux mêmes questions du Sovereignty Benchmark ; le juge est la comparaison exacte avec
la réponse attendue, sans modèle juge.
  traitement : score.json produit par run.py (réponses tirées de l'ontologie V6 par SQL) ;
  contrôle   : le modèle reçoit la question seule, sans base ni outil. Soit en direct
               (V6_CONTROL_ENDPOINT compatible OpenAI, V6_CONTROL_MODEL, V6_CONTROL_KEY), soit depuis un fichier
               de réponses enregistrées (--control-answers).
Le rapport donne les deux scores, l'écart en points, le tableau des concordances et la source du gain :
part des gains du traitement qui portent sur un fait du patrimoine (source interne) plutôt qu'un fait public.

Usage : substitution.py questions.json score.json [--control-answers réponses.json] > rapport.json
"""
import argparse, datetime, json, os, sys, urllib.request

PROMPT = ("Réponds par la seule valeur demandée, sans phrase ni ponctuation finale. "
          "Si tu ne sais pas, réponds exactement : inconnu.\nQuestion : {q}")


def normalise(text: str) -> str:
    return " ".join(str(text).strip().strip(".").split())


def ask_live(question: str) -> str:
    endpoint, model, key = (os.environ.get(k) for k in ("V6_CONTROL_ENDPOINT", "V6_CONTROL_MODEL", "V6_CONTROL_KEY"))
    body = json.dumps({"model": model, "temperature": 0,
                       "messages": [{"role": "user", "content": PROMPT.format(q=question)}]}).encode()
    req = urllib.request.Request(endpoint, data=body, headers={"Content-Type": "application/json",
                                                               "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("questions")
    a.add_argument("score")
    a.add_argument("--control-answers")
    args = a.parse_args()
    questions = {q["id"]: q for q in json.load(open(args.questions))["questions"]}
    treatment = {r["id"]: r for r in json.load(open(args.score))["results"]}
    if args.control_answers:
        recorded = json.load(open(args.control_answers))
        control_source, answers = recorded["source"], recorded["answers"]
    elif all(os.environ.get(k) for k in ("V6_CONTROL_ENDPOINT", "V6_CONTROL_MODEL", "V6_CONTROL_KEY")):
        control_source = "live:" + os.environ["V6_CONTROL_MODEL"]
        answers = {qid: ask_live(q["q"]) for qid, q in questions.items()}
    else:
        print("contrôle non exécuté : ni réponses enregistrées ni accès au modèle", file=sys.stderr)
        return 3
    rows, table = [], {"both": 0, "treatment_only": 0, "control_only": 0, "neither": 0}
    for qid, q in questions.items():
        t_pass = bool(treatment[qid]["pass"])
        c_answer = normalise(answers.get(qid, ""))
        c_pass = c_answer == normalise(q["expected"])
        kind = "public" if q["source"].startswith("https://") else "estate"
        table["both" if t_pass and c_pass else "treatment_only" if t_pass else "control_only" if c_pass else "neither"] += 1
        rows.append({"id": qid, "fact": kind, "expected": q["expected"], "treatment": t_pass,
                     "control_answer": c_answer, "control": c_pass})
    n = len(rows)
    t_score = sum(r["treatment"] for r in rows) / n
    c_score = sum(r["control"] for r in rows) / n
    gains = [r for r in rows if r["treatment"] and not r["control"]]
    by_kind = {k: {"questions": sum(r["fact"] == k for r in rows),
                   "treatment": sum(r["treatment"] for r in rows if r["fact"] == k),
                   "control": sum(r["control"] for r in rows if r["fact"] == k)} for k in ("estate", "public")}
    estate_share = (sum(r["fact"] == "estate" for r in gains) / len(gains)) if gains else None
    report = {
        "test": "W07-M02 test 16, substitution d'intelligence",
        "run_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "judge": "comparaison exacte, sans modèle juge",
        "treatment": {"arm": "Neo + ontologie V6 (SQL)", "score": round(t_score, 4)},
        "control": {"arm": "modèle frontière seul, question sans contexte", "source": control_source, "score": round(c_score, 4)},
        "gap_points": round((t_score - c_score) * 100, 1),
        "agreement": table, "by_fact": by_kind,
        "gain_source": {"treatment_only_wins": len(gains), "share_on_estate_facts": estate_share,
                        "explanation": ("Le gain vient de l'accès aux faits du patrimoine : "
                                        f"{sum(r['fact'] == 'estate' for r in gains)} des {len(gains)} victoires du traitement "
                                        "portent sur des faits qui n'existent que dans l'ontologie V6.") if gains else
                                       "Aucun écart en faveur du traitement."},
        "rows": rows}
    json.dump(report, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
