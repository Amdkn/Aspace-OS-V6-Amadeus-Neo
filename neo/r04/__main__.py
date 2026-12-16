"""NEO-R04 en ligne de commande (Python standard seulement).

  python3 -m neo.r04 router "tâche" [--prive] [--tests] [--critique] [--payant]
  python3 -m neo.r04 executer "tâche" [mêmes options]
  python3 -m neo.r04 juger DECISION --juste|--faux [--meilleur EXECUTANT] [--note "..."]
  python3 -m neo.r04 entrainer          # amorce + verdicts d'Amadeus -> tête locale
  python3 -m neo.r04 banc [--ecrire]
  python3 -m neo.r04 journal [--verifier]
"""
import argparse
import json
import os
import sys

from . import banc, journal
from . import router as R


def _etat(a):
    etat = {}
    if a.prive:
        etat["prive"] = True
    if a.tests:
        etat["a_tests"] = True
    if a.critique:
        etat["critique"] = True
    return etat


def main(argv=None):
    p = argparse.ArgumentParser(prog="neo.r04", description="Routeur souverain d'Amadeus Neo")
    sp = p.add_subparsers(dest="cmd", required=True)
    for nom in ("router", "executer"):
        q = sp.add_parser(nom)
        q.add_argument("tache")
        q.add_argument("--prive", action="store_true", help="données privées : local seulement")
        q.add_argument("--tests", action="store_true", help="la tâche a des tests : ajoute un vérificateur")
        q.add_argument("--critique", action="store_true")
        q.add_argument("--payant", action="store_true", help="autorise un exécutant payant (GO d'Amadeus)")
    j = sp.add_parser("juger")
    j.add_argument("decision")
    g = j.add_mutually_exclusive_group(required=True)
    g.add_argument("--juste", action="store_true")
    g.add_argument("--faux", action="store_true")
    j.add_argument("--meilleur")
    j.add_argument("--note", default="")
    sp.add_parser("entrainer")
    b = sp.add_parser("banc")
    b.add_argument("--ecrire", action="store_true")
    jo = sp.add_parser("journal")
    jo.add_argument("--verifier", action="store_true")
    a = p.parse_args(argv)

    if a.cmd in ("router", "executer"):
        rt = R.Routeur()
        etat = _etat(a)
        d = rt.router(a.tache, etat, a.payant) if a.cmd == "router" else rt.executer(a.tache, etat, a.payant)
        print(json.dumps(d, ensure_ascii=False, indent=2))
    elif a.cmd == "juger":
        print(json.dumps(R.juger(a.decision, a.juste, a.meilleur, a.note), ensure_ascii=False))
    elif a.cmd == "entrainer":
        pool = R.charger_pool()
        ids = [e["id"] for e in pool]
        etiq = R.lire_etiquettes(R.AMORCE) + journal.etiquettes()
        tete, info = R.entrainer(etiq, ids, [e.get("cout", 0) for e in pool])
        os.makedirs(os.path.dirname(R.chemin_tete()), exist_ok=True)
        tete.sauver(R.chemin_tete())
        print(json.dumps(dict(info, tete=R.chemin_tete()), ensure_ascii=False, indent=2))
    elif a.cmd == "banc":
        print(json.dumps(banc.principal(a.ecrire), ensure_ascii=False, indent=2))
    elif a.cmd == "journal":
        if a.verifier:
            err = journal.verifier()
            print("journal intact" if not err else "\n".join(err))
            return 1 if err else 0
        for ev in journal.lire():
            print(json.dumps(ev, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
