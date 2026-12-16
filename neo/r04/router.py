"""Le routeur NEO-R04 : la tête choisit, la politique borne, le chef d'orchestre écrit le flux,
le journal garde tout pour qu'Amadeus juge."""
import hashlib
import json
import os

from . import conductor, journal, policy, workers
from .encoder import DIM, HashingEncoder
from .head import TeteSelection, softmax

ICI = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(ICI, "pool.json")
AMORCE = os.path.join(ICI, "donnees", "amorce.jsonl")
SCORE_INCONNU = 0.3  # un exécutant que personne n'a jugé sur une tâche


def charger_pool(chemin=None):
    with open(chemin or POOL, encoding="utf-8") as f:
        return json.load(f)["executants"]


def chemin_tete():
    return os.environ.get("NEO_R04_TETE") or os.path.join(os.path.expanduser("~"), ".aspace", "neo-r04", "tete.json")


def lire_etiquettes(chemin):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip() and not l.startswith("#")]


def jeu(etiquettes, ids, encodeur):
    return [(encodeur.encode(e["tache"], e.get("etat")), [float(e["scores"].get(i, SCORE_INCONNU)) for i in ids])
            for e in etiquettes]


def entrainer(etiquettes, ids, couts=None, encodeur=None, tau=0.1, epoques=40, generations=40, graine=0):
    """Étape 1 de Fugu (imitation KL) puis étape 2 (valeurs singulières par sep-CMA-ES)."""
    encodeur = encodeur or HashingEncoder()
    donnees = jeu(etiquettes, ids, encodeur)
    tete = TeteSelection(ids, encodeur.dim, graine=graine)
    pertes = tete.entrainer_kl(donnees, tau=tau, epoques=epoques, graine=graine)
    avant, apres = tete.regler_es(donnees, couts=couts, penalite_cout=0.05, generations=generations, graine=graine)
    return tete, {"perte_kl_debut": round(pertes[0], 4), "perte_kl_fin": round(pertes[-1], 4),
                  "note_es_avant": round(avant, 4), "note_es_apres": round(apres, 4), "exemples": len(donnees)}


class Routeur:
    def __init__(self, pool=None, tete=None, encodeur=None, chemin_journal=None):
        self.pool = pool if pool is not None else charger_pool()
        self.par_id = {e["id"]: e for e in self.pool}
        self.encodeur = encodeur or HashingEncoder()
        self.chemin_journal = chemin_journal
        if tete is None:
            ct = chemin_tete()
            if os.path.exists(ct):
                tete = TeteSelection.charger(ct)
            else:
                ids = [e["id"] for e in self.pool]
                tete, _ = entrainer(lire_etiquettes(AMORCE), ids, [e.get("cout", 0) for e in self.pool], self.encodeur)
        self.tete = tete

    def _probs(self, texte, etat):
        x = self.encodeur.encode(texte, etat)
        return dict(zip(self.tete.executants, self.tete.logits(x)))

    def router(self, texte, etat=None, autoriser_payant=False, palier="local", exclus_fournisseurs=(), exclus_ids=(), journaliser=True):
        etat = etat or {}
        logits = self._probs(texte, etat)
        trace, p = [], palier
        while True:
            ok, raisons = policy.eligibles(self.pool, etat, p, autoriser_payant, exclus_fournisseurs, exclus_ids)
            ok = [e for e in ok if e["id"] in logits]
            if ok:
                break
            trace.append({"palier": p, "incident": "aucun exécutant éligible", "raisons": raisons})
            action, p2, pourquoi = policy.apres_incident({"type": "indisponible", "mesure": "0 exécutant"}, p, etat)
            if action != "monter":
                d = {"id": None, "tache": texte, "etat": etat, "choisi": None, "palier": p, "flux": None,
                     "arret": pourquoi, "trace": trace}
                return self._journaliser(d) if journaliser else d
            p = p2
        pr = softmax([logits[e["id"]] for e in ok])
        classement = sorted(zip(ok, pr), key=lambda t: -t[1])
        flux = conductor.ecrire_flux(texte, classement, etat)
        d = {"id": hashlib.sha256((texte + json.dumps(etat, sort_keys=True)).encode()).hexdigest()[:12],
             "tache": texte, "etat": etat, "palier": p, "choisi": classement[0][0]["id"],
             "probabilites": {e["id"]: round(q, 4) for e, q in classement},
             "exclus": raisons, "flux": flux, "trace": trace, "tete": getattr(self.encodeur, "nom", "?")}
        return self._journaliser(d) if journaliser else d

    def _journaliser(self, d):
        if d.get("id"):
            d["id"] = "%s-%d" % (d["id"], len(journal.lire(self.chemin_journal)) + 1)
        ev = journal.ajouter("neo-r04", "decision", d, self.chemin_journal)
        d["seq"] = ev["seq"]
        return d

    def executer(self, texte, etat=None, autoriser_payant=False, delai=120, max_reroutages=3, appel=None):
        """Exécute le flux. Sur incident mesuré : autre exécutant au même palier, puis palier suivant
        (sauf données privées). Sur refus : autre fournisseur au même palier. Coupe-circuit à
        `max_reroutages` par étape (ADR 0009)."""
        appel = appel or workers.executer
        etat = etat or {}
        d = self.router(texte, etat, autoriser_payant)
        if not d.get("flux") or not d["flux"]["etapes"]:
            return d
        sorties, journal_etapes = {}, []
        for s in d["flux"]["etapes"]:
            consigne = s["sous_tache"]
            if s["acces"]:
                consigne += "\n\n" + "\n\n".join("Réponse %d :\n%s" % (a, sorties.get(a, "")) for a in s["acces"])
            ex, palier, exclus_ids, exclus_f, essais = self.par_id[s["executant"]], d["palier"], [], [], 0
            while True:
                r = appel(ex, consigne, delai)
                journal_etapes.append({"etape": s["n"], "executant": ex["id"], "statut": r["statut"],
                                       "duree_s": r["duree_s"], "detail": r.get("detail", "")})
                if r["statut"] == "ok":
                    sorties[s["n"]] = r["sortie"]
                    break
                essais += 1
                if essais > max_reroutages:
                    sorties[s["n"]] = ""
                    journal_etapes.append({"etape": s["n"], "arret": "coupe-circuit : %d reroutages" % max_reroutages})
                    break
                inc = {"type": {"delai": "delai", "indisponible": "indisponible", "refus": "refus"}.get(r["statut"], "erreur"),
                       "mesure": r.get("duree_s")}
                action, p2, pourquoi = policy.apres_incident(inc, palier, etat)
                if action == "arreter":
                    journal_etapes.append({"etape": s["n"], "arret": pourquoi})
                    sorties[s["n"]] = ""
                    break
                if action == "autre_fournisseur":
                    exclus_f.append(ex.get("fournisseur"))
                else:
                    exclus_ids.append(ex["id"])
                d2 = self.router(s["sous_tache"], etat, autoriser_payant, palier, exclus_f, exclus_ids, journaliser=False)
                if not d2.get("choisi") and action == "monter":
                    d2 = self.router(s["sous_tache"], etat, autoriser_payant, p2, exclus_f, exclus_ids, journaliser=False)
                if not d2.get("choisi"):
                    journal_etapes.append({"etape": s["n"], "arret": "plus d'exécutant permis : la tâche attend Amadeus"})
                    sorties[s["n"]] = ""
                    break
                ex, palier = self.par_id[d2["choisi"]], d2["palier"]
                journal_etapes.append({"etape": s["n"], "reroutage": ex["id"], "palier": palier, "pourquoi": pourquoi})
        derniere = d["flux"]["etapes"][-1]["n"]
        res = {"decision": d["id"], "seq_decision": d.get("seq"), "etapes": journal_etapes,
               "reponse": sorties.get(derniere, ""), "a_juger_par": "amadeus"}
        journal.ajouter("neo-r04", "execution", res, self.chemin_journal)
        d["execution"] = res
        return d


def juger(decision, juste, meilleur=None, note="", chemin_journal=None):
    """Le verdict d'Amadeus : la seule source de vérité sur la qualité d'un routage."""
    return journal.ajouter("amadeus", "verdict", {"decision": decision, "juste": bool(juste),
                                                   "meilleur": meilleur, "note": note}, chemin_journal)
