"""Le chef d'orchestre au travail : une décision typée, étalonnée, qui ne s'arrête jamais sur un doute.

DecisionEstimate (AMD-S06, System One étalonné) : le choix d'un exécutant, la distribution complète,
la forme du flux, la valeur attendue, la confiance et la profondeur réellement utilisée. Quand la
confiance est trop basse, le chef ne s'arrête pas (règle d'Amadeus : l'incertitude déclenche un essai
réversible, jamais un arrêt) : il passe en meilleur-de-N sur les exécutants locaux, et Amadeus juge.
Seuls les exécutants permis sont choisis (principe 2). Aucune phrase n'est générée : tout sort de
produits de matrices sur le processeur.
"""
import json
import os
import time

import numpy as np

from neo.r04 import router as R04

from . import poids as P
from . import principes
from .jetons import lot, traits
from .modele import FORMES, ChefNano

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER_POIDS = os.path.join(ICI, "poids")


def dossier_local():
    """Poids appris sur les verdicts d'Amadeus : restent sur sa machine (données privées en local)."""
    return os.environ.get("NEO_CHEF_POIDS") or os.path.join(os.path.expanduser("~"), ".aspace", "neo-chef")


def _softmax(x, T=1.0):
    z = (x - x.max()) / T
    e = np.exp(z)
    return e / e.sum()


class Chef:
    def __init__(self, modele, temperatures=None, seuil_sortie=0.75, seuil_abstention=0.35, pool=None):
        self.m = modele
        pool = pool if pool is not None else R04.charger_pool()
        par_id = {e["id"]: e for e in pool}
        self.pool = pool
        self.masque = np.array([principes.permis(par_id.get(i, {})) for i in modele.executants])
        self.temperatures = {int(k): float(v) for k, v in (temperatures or {}).items()}
        self.seuil_sortie, self.seuil_abstention = seuil_sortie, seuil_abstention

    # --- persistance ---
    def sauver(self, chemin, extra=None):
        meta = {"config": self.m.nom_config, "executants": json.dumps(self.m.executants),
                "temperatures": json.dumps(self.temperatures), "seuil_sortie": self.seuil_sortie,
                "seuil_abstention": self.seuil_abstention}
        meta.update(extra or {})
        return P.ecrire(chemin, self.m.etat_poids(), meta)

    @classmethod
    def charger(cls, chemin):
        w, meta = P.lire(chemin)
        m = ChefNano(json.loads(meta["executants"]), meta["config"], poids=w)
        return cls(m, json.loads(meta.get("temperatures", "{}")), float(meta.get("seuil_sortie", 0.75)),
                   float(meta.get("seuil_abstention", 0.35)))

    @classmethod
    def par_defaut(cls, role="champion"):
        local = os.path.join(dossier_local(), role + ".safetensors")
        chemin = local if os.path.exists(local) else os.path.join(DOSSIER_POIDS, role + ".safetensors")
        return cls.charger(chemin)

    # --- décision ---
    def decider(self, texte, adaptatif=True, autoriser_payant=False, etat=None):
        t0 = time.perf_counter()
        ids, lg = lot([texte])
        m = self.m
        dec = None
        for s, r in m.progressif(ids, lg, traits([texte], [etat])):
            o = m.tetes(r, s)
            T = self.temperatures.get(s, 1.0)
            masque = self.masque if not autoriser_payant else np.array(
                [principes.permis(e, True) for e in self._pool_ordonne()])
            l = np.where(masque, o["executant"].v[0], -np.inf)
            p = _softmax(l, T)
            pf = _softmax(o["forme"].v[0])
            i = int(p.argmax())
            dec = {"choix": m.executants[i], "distribution": {e: round(float(q), 4) for e, q in zip(m.executants, p)},
                   "forme": FORMES[int(pf.argmax())], "formes": {f: round(float(q), 4) for f, q in zip(FORMES, pf)},
                   "valeur": round(float(1 / (1 + np.exp(-o["valeur"].v[0, 0]))), 4),
                   "confiance": round(float(p.max()), 4), "profondeur": s, "profondeur_max": m.L}
            if adaptatif and dec["confiance"] >= self.seuil_sortie:
                break
        dec["incertain"] = dec["confiance"] < self.seuil_abstention
        if dec["incertain"]:
            dec["forme"] = "meilleur_de_n"
            dec["pourquoi_forme"] = principes.REGLE_INCERTITUDE
        dec["juge"] = "amadeus"
        dec["latence_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        dec["schema"] = "aspace.v6.neo-chef.decision-estimate.v1"
        return dec

    def _pool_ordonne(self):
        par_id = {e["id"]: e for e in self.pool}
        return [par_id.get(i, {}) for i in self.m.executants]

    def logits(self, texte, etat=None):
        ids, lg = lot([texte])
        s = self.m.sorties[-1]
        r = self.m.encoder(ids, lg, traits([texte], [etat]))[s]
        return self.m.tetes(r, s)["executant"].v[0] / self.temperatures.get(s, 1.0)
