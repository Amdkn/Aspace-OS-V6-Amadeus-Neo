"""Les données du chef d'orchestre : les verdicts d'Amadeus d'abord, l'amorce ensuite.

Source 1, la seule qui fait foi : les verdicts qu'Amadeus pose dans le journal de NEO-R04
(`python3 -m neo.r04 juger`). Chacun pèse `POIDS_VERDICT` fois une ligne d'amorce.
Source 2 : l'amorce de NEO-R04 (mes a priori sur les modèles locaux), en attendant ses verdicts.
Source 3, sans étiquette : le texte de toutes les demandes, pour la phase JEPA.

Le simulateur de récompense (banc de NEO-R04) sert à la phase GRPO des formes de flux ; il est marqué
comme simulation partout où il intervient.
"""
import math

from neo.r04 import banc as banc_r04
from neo.r04 import journal
from neo.r04 import router as R04

POIDS_VERDICT = 5.0
SCORE_INCONNU = R04.SCORE_INCONNU
COUT_ETAPE = 0.02
NB_ETAPES = {"seul": 1, "producteur_verificateur": 2, "meilleur_de_n": 4}


def exemples(ids, chemin_journal=None, avec_journal=True):
    out = []
    for e in R04.lire_etiquettes(R04.AMORCE):
        out.append({"tache": e["tache"], "scores": [float(e["scores"].get(i, SCORE_INCONNU)) for i in ids],
                    "connus": [i in e["scores"] for i in ids], "poids": 1.0, "source": e.get("source", "amorce")})
    if avec_journal:
        for e in journal.etiquettes(chemin_journal):
            out.append({"tache": e["tache"], "scores": [float(e["scores"].get(i, SCORE_INCONNU)) for i in ids],
                        "connus": [i in e["scores"] for i in ids], "poids": POIDS_VERDICT, "source": e["source"]})
    return out


def cible_douce(scores, tau=0.1):
    m = max(scores)
    e = [math.exp((s - m) / tau) for s in scores]
    t = sum(e)
    return [x / t for x in e]


def recompense_simulee(scores, i_exec, forme, i_verif=None, ids=None):
    """Récompense attendue d'un flux, façon Fugu Ultra (0,5 si lisible mais faux, 1 si juste),
    moins un petit coût par étape. scores : probabilités de réussite par exécutant (simulation)."""
    p = scores[i_exec]
    if forme == "producteur_verificateur":
        pv = max(s for j, s in enumerate(scores) if j != i_exec) if i_verif is None else scores[i_verif]
        p = p + (1 - p) * 0.5 * pv
    elif forme == "meilleur_de_n":
        top = sorted(scores, reverse=True)[:3]
        echec = 1.0
        for s in top:
            echec *= (1 - s)
        p = (1 - echec) * 0.9 + p * 0.1  # la synthèse ne garde pas toujours la bonne réponse
    return 0.5 + 0.5 * p - COUT_ETAPE * (NB_ETAPES[forme] - 1)


def epreuve(n_par_famille=20, graine=11):
    """Tâches jamais vues à l'entraînement (formulations différentes), avec leur famille cachée."""
    return banc_r04.taches("epreuve", n_par_famille, graine)


VERITE = banc_r04.VERITE
