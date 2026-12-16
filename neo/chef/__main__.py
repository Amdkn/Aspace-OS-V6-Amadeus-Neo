"""Le chef d'orchestre souverain d'Amadeus Neo, en ligne de commande (Python + numpy, processeur seul).

  python3 -m neo.chef decider "tâche" [--complet] [--payant]
  python3 -m neo.chef entrainer [--config nano-4x128] [--rapide] [--depot]
  python3 -m neo.chef apprendre [--rapide]      # tes verdicts (python3 -m neo.r04 juger ...) -> poids locaux
  python3 -m neo.chef banc [--ecrire]
  python3 -m neo.chef duel                       # champion contre challenger, promotion si meilleur
  python3 -m neo.chef verifier                   # manifeste SHA-256 et principes fondateurs

Les poids appris sur tes verdicts restent dans ~/.aspace/neo-chef (principe 4) ; ceux du dépôt
ne sont appris que sur l'amorce publique.
"""
import argparse
import json
import os
import sys

from neo.r04 import banc as banc_r04
from neo.r04 import router as R04

from . import banc, donnees, entrainement, principes
from . import poids as P
from .chef import DOSSIER_POIDS, Chef, dossier_local
from .modele import ChefNano

RACINE_DEPOT = os.path.dirname(os.path.dirname(DOSSIER_POIDS.rstrip(os.sep).rsplit(os.sep, 1)[0]))


def _textes_jepa(ex):
    return [e["tache"] for e in ex] + [t["tache"] for t in banc_r04.taches("entrainement", 30, 99)]


def former(config, avec_verdicts, rapide, graine=0, depart=None, progres=None):
    pool = R04.charger_pool()
    ids = [e["id"] for e in pool]
    ex = donnees.exemples(ids, avec_journal=avec_verdicts)
    erreurs = principes.verifier_etiquettes(ex)
    if erreurs:
        raise SystemExit("\n".join(erreurs))
    m = ChefNano(ids, config, graine=graine, poids=depart)
    info = entrainement.entrainer(m, ex, _textes_jepa(ex), rapide=rapide, graine=graine, journal_progres=progres)
    info["verdicts_amadeus"] = sum(1 for e in ex if e["source"].startswith("verdict:"))
    return Chef(m, info["etalonnage"], pool=pool), info


def sauver(chef, role, avec_verdicts, info, depot=False):
    dossier = DOSSIER_POIDS if depot else dossier_local()
    chemin = os.path.join(dossier, role + ".safetensors")
    erreurs = principes.verifier_destination(chemin, avec_verdicts, RACINE_DEPOT)
    if erreurs:
        raise SystemExit("\n".join(erreurs))
    os.makedirs(dossier, exist_ok=True)
    chef.sauver(chemin, {"entraine_sur": "amorce+verdicts" if avec_verdicts else "amorce",
                         "duree_s": str(info.get("duree_s"))})
    existants = [os.path.join(dossier, f) for f in sorted(os.listdir(dossier)) if f.endswith(".safetensors")]
    P.ecrire_manifeste(dossier, existants, {"principes": list(principes.PRINCIPES)})
    return chemin


def main(argv=None):
    p = argparse.ArgumentParser(prog="neo.chef", description="Chef d'orchestre souverain d'Amadeus Neo")
    sp = p.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("decider")
    d.add_argument("tache")
    d.add_argument("--complet", action="store_true", help="toute la profondeur, sans sortie anticipée")
    d.add_argument("--payant", action="store_true", help="autorise un exécutant payant (GO d'Amadeus)")
    e = sp.add_parser("entrainer")
    e.add_argument("--config", default="nano-4x128")
    e.add_argument("--role", default="champion")
    e.add_argument("--rapide", action="store_true")
    e.add_argument("--depot", action="store_true", help="écrit dans le dépôt (amorce publique seulement)")
    a = sp.add_parser("apprendre")
    a.add_argument("--rapide", action="store_true")
    b = sp.add_parser("banc")
    b.add_argument("--ecrire", action="store_true")
    sp.add_parser("duel")
    sp.add_parser("verifier")
    a = p.parse_args(argv)

    if a.cmd == "decider":
        print(json.dumps(Chef.par_defaut().decider(a.tache, adaptatif=not a.complet, autoriser_payant=a.payant),
                         ensure_ascii=False, indent=2))
    elif a.cmd == "entrainer":
        chef, info = former(a.config, avec_verdicts=not a.depot, rapide=a.rapide, progres=print)
        print(sauver(chef, a.role, not a.depot, info, depot=a.depot))
    elif a.cmd == "apprendre":
        base = Chef.par_defaut()
        chef, info = former(base.m.nom_config, True, a.rapide, depart=base.m.etat_poids(), progres=print)
        if info["verdicts_amadeus"] == 0:
            print("aucun verdict d'Amadeus dans le journal : juge des décisions avec `python3 -m neo.r04 juger`")
            return 0
        print(sauver(chef, "champion", True, info))
    elif a.cmd == "banc":
        r = banc.comparer(Chef.par_defaut())
        if a.ecrire:
            os.makedirs(os.path.dirname(banc.RESULTAT), exist_ok=True)
            with open(banc.RESULTAT, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=2)
                f.write("\n")
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif a.cmd == "duel":
        champ = Chef.par_defaut("champion")
        try:
            chall = Chef.par_defaut("challenger")
        except FileNotFoundError:
            print("pas de challenger : `python3 -m neo.chef entrainer --config nano-8x256 --role challenger`")
            return 0
        mc, mh = banc.mesurer(champ), banc.mesurer(chall)
        promu = mh["reussite_attendue"] > mc["reussite_attendue"] + 0.01 and mh["appels_payants"] == 0
        print(json.dumps({"champion": mc, "challenger": mh, "promotion": promu,
                          "regle": "promu si réussite > champion + 0,01 et zéro appel payant ; Amadeus garde le dernier mot"},
                         ensure_ascii=False, indent=2))
    elif a.cmd == "verifier":
        err = []
        for dossier in (DOSSIER_POIDS, dossier_local()):
            if os.path.exists(os.path.join(dossier, "MANIFESTE.json")):
                err += P.verifier_manifeste(dossier)
        chef = Chef.par_defaut()
        err += principes.verifier_pool(chef.m.executants, R04.charger_pool())
        print("\n".join(err) if err else "poids intacts, principes respectés")
        return 1 if err else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
