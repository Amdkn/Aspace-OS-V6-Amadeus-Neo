"""Brief STAP « reanimate » (ADR 0031, chaînes 1 et 4, P09 : chaque réussite laisse une compétence).

Concept relevé dans reanimate (MIT, révision 3f7a55a) et réécrit, rien n'est copié :
une animation observée devient une recette (déclencheur, étapes, décalages, durées, familles de courbes),
comparée à l'observation avec une tolérance de temps fixée par le niveau de fidélité.
V6 y ajoute sa règle : une recette n'entre au catalogue qu'avec le reçu « verified » de son rendu
(estate/stap/video_receipt.py), et elle se relit à l'identique.
"""
import json

FIDELITY = {"mouvement": 80, "pixel": 40}  # tolérance en millisecondes sur chaque étape
EASING_FAMILIES = {"lineaire", "entree", "sortie", "entree-sortie", "ressort"}


class RecipeError(ValueError):
    pass


def validate(recipe):
    if recipe.get("fidelity") not in FIDELITY:
        raise RecipeError("niveau de fidélité inconnu")
    if not recipe.get("trigger"):
        raise RecipeError("déclencheur requis")
    steps = recipe.get("steps") or []
    if not steps:
        raise RecipeError("au moins une étape")
    for s in steps:
        if not s.get("target") or not s.get("property"):
            raise RecipeError("chaque étape nomme sa cible et sa propriété")
        if s.get("easing") not in EASING_FAMILIES:
            raise RecipeError(f"famille de courbe inconnue : {s.get('easing')}")
        if not (isinstance(s.get("start_ms"), int) and s["start_ms"] >= 0 and isinstance(s.get("duration_ms"), int) and s["duration_ms"] > 0):
            raise RecipeError("début et durée en millisecondes entières")
    return True


def matches(recipe, observed):
    """Compare la recette à une observation (même forme). Renvoie la liste des écarts."""
    tol = FIDELITY[recipe["fidelity"]]
    gaps = []
    if recipe["trigger"] != observed.get("trigger"):
        gaps.append("déclencheur différent")
    a = sorted(recipe["steps"], key=lambda s: (s["start_ms"], s["target"]))
    b = sorted(observed.get("steps", []), key=lambda s: (s["start_ms"], s["target"]))
    if [(s["target"], s["property"]) for s in a] != [(s["target"], s["property"]) for s in b]:
        return gaps + ["ordre ou cibles différents"]
    for x, y in zip(a, b):
        if abs(x["start_ms"] - y["start_ms"]) > tol or abs(x["duration_ms"] - y["duration_ms"]) > tol:
            gaps.append(f"{x['target']}.{x['property']} hors tolérance ({tol} ms)")
        if x["easing"] != y["easing"]:
            gaps.append(f"{x['target']}.{x['property']} : courbe {x['easing']} au lieu de {y['easing']}")
    return gaps


class Catalogue:
    def __init__(self):
        self._items = {}

    def admit(self, name, recipe, receipt):
        validate(recipe)
        if not receipt or receipt.get("status") != "verified":
            raise RecipeError("une recette entre seulement avec le reçu vérifié de son rendu")
        self._items[name] = {"recipe": recipe, "receipt_output": receipt["output_sha256"]}
        return self._items[name]

    def dump(self):
        return json.dumps(self._items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    @classmethod
    def load(cls, text):
        c = cls()
        c._items = json.loads(text)
        return c
