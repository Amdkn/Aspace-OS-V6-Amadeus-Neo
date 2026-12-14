"""Brief STAP « reanimate » : recettes d'animation admises sur preuve."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from animation_recipe import Catalogue, RecipeError, matches, validate  # noqa: E402
from video_receipt import receipt  # noqa: E402

RECIPE = {
    "fidelity": "mouvement",
    "trigger": "entree-dans-la-vue",
    "steps": [
        {"target": "titre", "property": "opacity", "start_ms": 0, "duration_ms": 400, "easing": "sortie"},
        {"target": "carte-1", "property": "y", "start_ms": 120, "duration_ms": 500, "easing": "ressort"},
        {"target": "carte-2", "property": "y", "start_ms": 240, "duration_ms": 500, "easing": "ressort"},
    ],
}


def rendered():
    tl = {"duration": 1, "beats": [{"at": 0, "name": "titre"}, {"at": 0.74, "name": "fin"}]}
    return receipt(producer="claude", source_code="recette", frame_fn=lambda n: bytes((n * 9 + i) % 256 for i in range(6)), fps=10, timeline=tl)


class Recipes(unittest.TestCase):
    def test_une_observation_dans_la_tolerance_correspond(self):
        obs = copy.deepcopy(RECIPE)
        obs["steps"][1]["start_ms"] += 70
        self.assertEqual(matches(RECIPE, obs), [])

    def test_ecarts_detectes(self):
        obs = copy.deepcopy(RECIPE)
        obs["steps"][2]["duration_ms"] += 200
        obs["steps"][0]["easing"] = "lineaire"
        gaps = matches(RECIPE, obs)
        self.assertEqual(len(gaps), 2)
        obs["steps"].pop()
        self.assertIn("ordre ou cibles différents", matches(RECIPE, obs))

    def test_recette_invalide_refusee(self):
        bad = copy.deepcopy(RECIPE)
        bad["steps"][0]["easing"] = "rebond-magique"
        with self.assertRaises(RecipeError):
            validate(bad)

    def test_admission_seulement_avec_recu_verifie(self):
        cat = Catalogue()
        with self.assertRaises(RecipeError):
            cat.admit("cartes", RECIPE, None)
        with self.assertRaises(RecipeError):
            cat.admit("cartes", RECIPE, dict(rendered(), status="rejected"))
        cat.admit("cartes", RECIPE, rendered())
        again = Catalogue.load(cat.dump())
        self.assertEqual(again.dump(), cat.dump())


if __name__ == "__main__":
    unittest.main()
