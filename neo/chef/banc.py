"""Banc d'épreuve du chef d'orchestre, face à NEO-R04, au meilleur exécutant seul et à l'oracle.

Mêmes tâches d'épreuve que NEO-R04 (formulations jamais vues à l'entraînement), mêmes forces cachées
(table VERITE). C'est une simulation : elle mesure la mécanique, pas la qualité réelle des modèles
locaux. La mesure réelle vient des verdicts d'Amadeus.

Mesures : réussite attendue, bon exécutant choisi, récompense des flux (forme choisie), profondeur
moyenne utilisée (sorties adaptatives), latence p50/p95, mémoire de pointe, étalonnage (Brier, ECE),
abstention et réussite sur ce qui n'est pas abstenu, appels payants.
"""
import os
import time
import tracemalloc

import numpy as np

from neo.r04 import banc as banc_r04
from neo.r04 import router as R04

from .donnees import VERITE, epreuve, recompense_simulee

ICI = os.path.dirname(os.path.abspath(__file__))
RESULTAT = os.path.join(ICI, "resultats", "banc-chef.json")


def ece(conf, ok, bins=10):
    conf, ok = np.asarray(conf), np.asarray(ok)
    e = 0.0
    for i in range(bins):
        m = (conf > i / bins) & (conf <= (i + 1) / bins)
        if m.any():
            e += m.mean() * abs(conf[m].mean() - ok[m].mean())
    return float(e)


def mesurer(chef, n_par_famille=20, graine=11):
    taches = epreuve(n_par_famille, graine)
    pool = {e["id"]: e for e in R04.charger_pool()}
    locaux = list(VERITE)
    reussite, reussite_fixe, bon, rec_flux, rec_regle, prof, lat, conf, payant, abst = [], [], [], [], [], [], [], [], 0, []
    chef.decider(taches[0]["tache"])  # chauffe
    tracemalloc.start()
    for t in taches:
        fam = t["famille"]
        scores = [VERITE.get(e, {}).get(fam, 0.0) for e in chef.m.executants]
        d = chef.decider(t["tache"])
        dfix = chef.decider(t["tache"], adaptatif=False)
        p = VERITE.get(d["choix"], {}).get(fam, 0.0)
        reussite.append(p)
        reussite_fixe.append(VERITE.get(dfix["choix"], {}).get(fam, 0.0))
        bon.append(float(p == max(VERITE[e][fam] for e in locaux)))
        i = chef.m.executants.index(d["choix"])
        rec_flux.append(recompense_simulee(scores, i, d["forme"]))
        rec_regle.append(recompense_simulee(scores, i, "seul"))
        prof.append(d["profondeur"])
        lat.append(d["latence_ms"])
        conf.append(d["confiance"])
        abst.append(d["incertain"])
        payant += int(pool.get(d["choix"], {}).get("payant", False))
    _, pic = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    reussite, conf, abst = np.array(reussite), np.array(conf), np.array(abst)
    garde = ~abst
    return {
        "reussite_attendue": round(float(reussite.mean()), 4),
        "reussite_profondeur_complete": round(float(np.mean(reussite_fixe)), 4),
        "bon_executant_choisi": round(float(np.mean(bon)), 4),
        "recompense_flux": {"forme_choisie_par_le_chef": round(float(np.mean(rec_flux)), 4),
                            "toujours_seul": round(float(np.mean(rec_regle)), 4)},
        "profondeur_moyenne": round(float(np.mean(prof)), 3), "profondeur_max": chef.m.L,
        "latence_ms": {"p50": round(float(np.percentile(lat, 50)), 2), "p95": round(float(np.percentile(lat, 95)), 2)},
        "memoire_pointe_mo": round(pic / 1e6, 2),
        "etalonnage": {"brier": round(float(((conf - reussite) ** 2).mean()), 4), "ece": round(ece(conf, reussite), 4)},
        "incertitude": {"taux_essai_reversible": round(float(abst.mean()), 4),
                        "reussite_quand_confiant": round(float(reussite[garde].mean()), 4) if garde.any() else None,
                        "regle": "incertain : meilleur-de-N sur les exécutants locaux, jamais un arrêt"},
        "appels_payants": payant,
        "taches_epreuve": len(taches),
    }


def comparer(chef, mesures=None):
    r04 = banc_r04.executer_banc()
    m = mesures or mesurer(chef)
    att = r04["reussite_attendue"]
    return {
        "schema": "aspace.v6.neo-chef.banc.v1",
        "nature": "simulation : forces des exécutants cachées, formulations d'épreuve jamais vues",
        "chef": dict(m, config=chef.m.nom_config, parametres=chef.m.nb_parametres(),
                     parametres_hors_embedding=chef.m.nb_parametres(sans_embedding=True)),
        "neo_r04_harnais": att["neo_r04"],
        "meilleur_executant_seul": att["meilleur_executant_seul"],
        "oracle": att["oracle"],
    }


def chronometre(fn):
    t = time.perf_counter()
    r = fn()
    return r, round(time.perf_counter() - t, 2)
