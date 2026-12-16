"""La souveraineté de NEO-R04, écrite en règles vérifiables.

Sources : l'artefact « Fuck Anthropic » d'Amadeus (7 décembre 2026) et les ADR 0011, 0012, 0013.
- Le harnais est l'actif, le modèle une pièce remplaçable : un exécutant n'est qu'une ligne de pool.json.
- Paliers : local d'abord ; distant gratuit puis frontière seulement sur incident MESURÉ (délai dépassé,
  moteur indisponible, boucle coupée, preuve rouge). Sans mesure, pas d'escalade.
- Sur refus d'un fournisseur : changement de fournisseur au même palier, jamais une montée de palier.
  S'il n'y en a pas, la tâche s'arrête et attend Amadeus.
- Aucun exécutant payant par défaut : il faut l'autorisation explicite (dépenser reste un GO d'Amadeus).
- Les données privées ne quittent jamais le palier local, quel que soit l'incident.
- Aucun fournisseur ne se note : le vérificateur d'un flux est d'un autre fournisseur que le producteur,
  et le verdict final est celui d'Amadeus (`juger`).
"""

PALIERS = ("local", "distant_gratuit", "frontiere")
INCIDENTS_MESURES = ("delai", "indisponible", "boucle", "preuve_rouge")


def rang(palier):
    return PALIERS.index(palier)


def eligibles(pool, etat, palier, autoriser_payant=False, exclus_fournisseurs=(), exclus_ids=()):
    """Les exécutants permis au palier donné, et la raison de chaque exclusion (pour le journal)."""
    etat = etat or {}
    ok, raisons = [], {}
    for e in pool:
        if not e.get("actif", True):
            raisons[e["id"]] = "inactif dans pool.json"
        elif e.get("comparaison_seulement"):
            raisons[e["id"]] = "comparaison externe seulement : jamais routé"
        elif e.get("payant") and not autoriser_payant:
            raisons[e["id"]] = "payant : jamais par défaut (GO d'Amadeus)"
        elif etat.get("prive") and e["palier"] != "local":
            raisons[e["id"]] = "données privées : palier local seulement"
        elif e["palier"] != palier:
            raisons[e["id"]] = "palier %s, palier courant %s" % (e["palier"], palier)
        elif e.get("fournisseur") in exclus_fournisseurs:
            raisons[e["id"]] = "fournisseur écarté après refus"
        elif e["id"] in exclus_ids:
            raisons[e["id"]] = "déjà en incident sur cette étape"
        else:
            ok.append(e)
    return ok, raisons


def apres_incident(incident, palier, etat):
    """Décide de la suite après un incident. Retourne (action, palier, raison).
    action : 'meme_palier' (autre exécutant), 'monter', 'autre_fournisseur', 'arreter'."""
    etat = etat or {}
    t = (incident or {}).get("type")
    if t == "refus":
        return "autre_fournisseur", palier, "refus : on change de fournisseur, on ne monte pas de palier"
    if t not in INCIDENTS_MESURES or (incident or {}).get("mesure") is None:
        return "arreter", palier, "incident sans mesure : pas d'escalade"
    if etat.get("prive"):
        return "meme_palier", palier, "données privées : on reste en local, autre exécutant ou attente"
    if rang(palier) + 1 < len(PALIERS):
        return "monter", PALIERS[rang(palier) + 1], "incident mesuré (%s) : palier suivant" % t
    return "arreter", palier, "dernier palier atteint"
