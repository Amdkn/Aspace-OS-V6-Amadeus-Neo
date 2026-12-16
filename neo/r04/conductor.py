"""Le chef d'orchestre de NEO-R04, au format publié de Fugu Ultra (Conductor).

Un flux compte cinq étapes au plus. Chaque étape porte une sous-tâche, l'exécutant choisi et la liste
des étapes précédentes qu'il a le droit de voir (isolation : un agent ne voit que ce qu'on lui ouvre).
Formes : seul, producteur puis vérificateur, meilleur-de-N puis synthèse.

Version 1 : les formes sont choisies par règles à partir de l'état de mission et de l'incertitude de la
tête. `recompense` est la récompense publiée de Fugu Ultra (0 illisible, 1 juste, 0,5 sinon) : elle
servira à entraîner un chef d'orchestre appris (phase 4 de NEO-R04) sur les verdicts d'Amadeus.
"""
import math

MAX_ETAPES = 5
JUGE_HUMAIN = "amadeus"


def entropie_normalisee(probs):
    p = [x for x in probs if x > 0]
    if len(p) < 2:
        return 0.0
    return -sum(x * math.log(x) for x in p) / math.log(len(p))


def ecrire_flux(tache, classement, etat, seuil_incertitude=0.92):
    """classement : liste de (exécutant, probabilité) des exécutants éligibles, du meilleur au moins bon."""
    etat = etat or {}
    if not classement:
        return {"forme": "aucun", "etapes": [], "juge_final": JUGE_HUMAIN}
    top = classement[0][0]
    autres_fournisseurs = [e for e, _ in classement[1:] if e.get("fournisseur") != top.get("fournisseur")]
    probs = [p for _, p in classement]
    incertain = len(classement) >= 3 and entropie_normalisee(probs) >= seuil_incertitude
    if incertain and top.get("nature") != "outil":
        producteurs = [e for e, _ in classement if e.get("nature") != "outil"][:3]
        etapes = [{"n": i + 1, "sous_tache": tache, "executant": e["id"], "acces": []}
                  for i, e in enumerate(producteurs)]
        etapes.append({"n": len(etapes) + 1, "executant": top["id"], "acces": [s["n"] for s in etapes],
                       "sous_tache": "Compare les réponses visibles, garde la plus juste et dis pourquoi."})
        forme = "meilleur_de_n"
    elif (etat.get("a_tests") or etat.get("critique")) and top.get("nature") != "outil":
        etapes = [{"n": 1, "sous_tache": tache, "executant": top["id"], "acces": []}]
        if autres_fournisseurs:
            etapes.append({"n": 2, "executant": autres_fournisseurs[0]["id"], "acces": [1],
                           "sous_tache": "Vérifie la réponse visible : erreurs, oublis, tests qui échoueraient."})
        forme = "producteur_verificateur"
    else:
        etapes = [{"n": 1, "sous_tache": tache, "executant": top["id"], "acces": []}]
        forme = "seul"
    return {"forme": forme, "etapes": etapes[:MAX_ETAPES], "juge_final": JUGE_HUMAIN}


def valider_flux(flux, ids_connus, fournisseur_de=None):
    """Un flux est lisible s'il a 1 à 5 étapes numérotées, des exécutants connus, des accès vers des
    étapes antérieures, et si aucune étape ne vérifie le travail de son propre fournisseur."""
    try:
        etapes = flux["etapes"]
        if not 1 <= len(etapes) <= MAX_ETAPES:
            return False
        for i, s in enumerate(etapes, 1):
            if s["n"] != i or s["executant"] not in ids_connus or not isinstance(s["sous_tache"], str):
                return False
            if any((not isinstance(a, int)) or a < 1 or a >= i for a in s["acces"]):
                return False
        if fournisseur_de and flux.get("forme") == "producteur_verificateur" and len(etapes) > 1:
            if fournisseur_de(etapes[0]["executant"]) == fournisseur_de(etapes[1]["executant"]):
                return False
        return True
    except (KeyError, TypeError):
        return False


def recompense(flux, ids_connus, juste, fournisseur_de=None):
    """Récompense de Fugu Ultra : 0 si le flux est illisible, 1 si le résultat final est juste, 0,5 sinon."""
    if not valider_flux(flux, ids_connus, fournisseur_de):
        return 0.0
    return 1.0 if juste else 0.5
