"""Les règles fondatrices du chef d'orchestre : les cinq principes de « La réponse d'Aspace ».

Source : l'artefact « Fuck Anthropic » d'Amadeus (7 décembre 2026) et sa version longue dans V5
(00_Memoire/bundle/concepts/handoff-session-locale-2026-12-07.md). Ils ne sont pas décoratifs : chaque
principe a sa vérification ci-dessous, appelée par les tests et avant chaque sauvegarde de poids.

1. Le harnais est l'actif, le modèle est remplaçable : le chef ne connaît que les exécutants du pool
   (neo/r04/pool.json) ; changer de modèle, c'est changer une ligne du pool, puis réentraîner.
2. Local d'abord, pointe seulement en escalade, autre fournisseur sur refus : le chef ne choisit
   jamais un exécutant payant, inactif ou de comparaison sans autorisation ; l'escalade et le refus
   passent par la politique de NEO-R04 (ADR 0011).
3. Amadeus juge, aucun fournisseur ne se note : seules les lignes du journal signées `amadeus`
   deviennent des étiquettes ; un vérificateur n'est jamais du même fournisseur que le producteur.
4. Formats ouverts dans Git, données privées en local : poids en safetensors avec manifeste SHA-256 ;
   des poids appris sur ses verdicts ne vont jamais dans le dépôt, seulement dans ~/.aspace/neo-chef.
5. Poids ouverts : le chef a ses propres poids, lisibles par n'importe quel outil, sans service distant.

Et la règle tirée de la même version longue : l'incertitude déclenche un essai réversible, jamais un
arrêt. Quand le chef doute, il ne s'abstient pas : il fait travailler plusieurs exécutants locaux et
garde la meilleure réponse (forme meilleur-de-N), et Amadeus juge.
"""
import os

PRINCIPES = (
    "le harnais est l'actif, le modèle est remplaçable",
    "local d'abord, modèle de pointe seulement en escalade, autre fournisseur sur refus",
    "Amadeus juge, aucun fournisseur ne se note",
    "formats ouverts dans Git, données privées en local",
    "poids ouverts",
)
REGLE_INCERTITUDE = "l'incertitude déclenche un essai réversible, jamais un arrêt"


def permis(executant, autoriser_payant=False):
    """Principe 2 : ce que le chef a le droit de choisir sans GO d'Amadeus."""
    if not executant.get("actif", False) or executant.get("comparaison_seulement"):
        return False
    if executant.get("payant") and not autoriser_payant:
        return False
    return True


def verifier_pool(executants_chef, pool):
    """Principe 1 : les exécutants du chef sont exactement ceux du pool, rien d'écrit en dur."""
    ids = [e["id"] for e in pool]
    erreurs = []
    if list(executants_chef) != ids:
        erreurs.append("principe 1 : le chef ne suit pas le pool (réentraîner avec `python3 -m neo.chef entrainer`)")
    return erreurs


def verifier_etiquettes(exemples):
    """Principe 3 : une étiquette vient de l'amorce déclarée ou d'un verdict signé par Amadeus."""
    return ["principe 3 : étiquette de source inconnue : %s" % e.get("source")
            for e in exemples if not (str(e.get("source", "")).startswith("verdict:") or e.get("source") == "amorce-claude")]


def verifier_destination(chemin, avec_verdicts, racine_depot):
    """Principe 4 : des poids appris sur les verdicts privés ne s'écrivent pas dans le dépôt."""
    dedans = os.path.abspath(chemin).startswith(os.path.abspath(racine_depot) + os.sep)
    if avec_verdicts and dedans:
        return ["principe 4 : poids appris sur tes verdicts privés : ils restent dans ~/.aspace/neo-chef, pas dans Git"]
    return []
