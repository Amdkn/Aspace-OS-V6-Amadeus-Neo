"""Preuves du chef d'orchestre souverain (AMADEUS Nano) : principes, calcul, poids, banc.

Exécution : python3 -I neo/chef/tests/test_chef.py   (Python 3 + numpy, processeur seul)
"""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(os.path.dirname(ICI)))
sys.path.insert(0, RACINE)

from neo.chef import autograd as ag  # noqa: E402
from neo.chef import banc, donnees, entrainement, jepa, principes  # noqa: E402
from neo.chef import poids as P  # noqa: E402
from neo.chef.chef import DOSSIER_POIDS, Chef  # noqa: E402
from neo.chef.jetons import jetons, lot, traits  # noqa: E402
from neo.chef.modele import ChefNano  # noqa: E402
from neo.r04 import router as R04  # noqa: E402

POOL = R04.charger_pool()
IDS = [e["id"] for e in POOL]
PERMIS = {e["id"] for e in POOL if principes.permis(e)}


def _gradient_numerique(f, x, eps=1e-6):
    g = np.zeros_like(x)
    it = np.nditer(x, flags=["multi_index"])
    for _ in it:
        i = it.multi_index
        a = x[i]
        x[i] = a + eps
        p = f()
        x[i] = a - eps
        m = f()
        x[i] = a
        g[i] = (p - m) / (2 * eps)
    return g


class Calcul(unittest.TestCase):
    def test_retropropagation_exacte(self):
        rnd = np.random.default_rng(0)
        W = ag.param(rnd.standard_normal((5, 4)))
        x = ag.T(rnd.standard_normal((3, 5)), requiert=False)
        g = ag.param(np.ones(4))
        cible = np.eye(4)[[0, 2, 1]]

        def perte():
            h = ag.rmsnorm((x @ W).tanh() * (x @ W).sigmoid() + (x @ W).silu(), g)
            return -(h.log_softmax() * cible).sum() + (h.exp().mean() * 0.1) + h[1].softplus().sum()
        l = perte()
        l.retropropager()
        for p in (W, g):
            num = _gradient_numerique(lambda: float(perte().v), p.v)
            self.assertTrue(np.allclose(p.g, num, atol=1e-5), "gradient faux")

    def test_bloc_ssm_differentiable(self):
        m = ChefNano(IDS, "micro-2x32", graine=3)
        ids, lg = lot(["écris un script python", "combien font 12 fois 7"])
        tr = traits(["écris un script python", "combien font 12 fois 7"])

        def perte():
            reps = m.encoder(ids, lg, tr)
            return sum((m.tetes(r, s)["executant"].log_softmax()[:, 0]).sum() for s, r in reps.items())
        l = perte()
        for p in m.p.values():
            p.g = None
        l.retropropager()
        for nom in ("b0.A_log", "b1.W_lam", "b0.W_th", "s2.W"):
            p = m.p[nom]
            sous = p.v.reshape(-1)[:6]
            num = []
            for k in range(len(sous)):
                a = p.v.flat[k]
                p.v.flat[k] = a + 1e-6
                hp = float(perte().v)
                p.v.flat[k] = a - 1e-6
                hm = float(perte().v)
                p.v.flat[k] = a
                num.append((hp - hm) / 2e-6)
            self.assertTrue(np.allclose(p.g.reshape(-1)[:6], num, atol=1e-4), nom)

    def test_jetons_stables(self):
        self.assertEqual(jetons("Écris 999 tests"), jetons("écris 123 tests"))
        self.assertEqual(len(lot(["a", "b c d"])[0][0]), len(lot(["a", "b c d"])[0][1]))

    def test_sigreg_repere_l_effondrement(self):
        rnd = np.random.default_rng(0)
        gauss = ag.T(rnd.standard_normal((256, 16)), requiert=False)
        effondre = ag.T(np.ones((256, 16)) * 0.3 + rnd.standard_normal((256, 16)) * 0.01, requiert=False)
        self.assertLess(float(jepa.sigreg(gauss, np.random.default_rng(1)).v),
                        float(jepa.sigreg(effondre, np.random.default_rng(1)).v) / 5)


class Principes(unittest.TestCase):
    def test_cinq_principes_ecrits(self):
        self.assertEqual(len(principes.PRINCIPES), 5)
        self.assertIn("jamais un arrêt", principes.REGLE_INCERTITUDE)

    def test_local_d_abord_jamais_payant(self):
        payant = {"id": "x", "actif": True, "payant": True}
        self.assertFalse(principes.permis(payant))
        self.assertTrue(principes.permis(payant, autoriser_payant=True))
        self.assertFalse(principes.permis({"id": "y", "actif": True, "comparaison_seulement": True}, True))
        self.assertFalse(principes.permis({"id": "z", "actif": False}))

    def test_amadeus_juge(self):
        self.assertEqual(principes.verifier_etiquettes([{"source": "verdict:4"}, {"source": "amorce-claude"}]), [])
        self.assertTrue(principes.verifier_etiquettes([{"source": "auto-evaluation:gemma"}]))

    def test_verdicts_prives_hors_du_depot(self):
        dedans = os.path.join(RACINE, "neo", "chef", "poids", "champion.safetensors")
        self.assertTrue(principes.verifier_destination(dedans, True, RACINE))
        self.assertEqual(principes.verifier_destination(dedans, False, RACINE), [])
        self.assertEqual(principes.verifier_destination("/tmp/x/champion.safetensors", True, RACINE), [])

    def test_le_chef_suit_le_pool(self):
        self.assertEqual(principes.verifier_pool(IDS, POOL), [])
        self.assertTrue(principes.verifier_pool(IDS[:-1], POOL))


class Poids(unittest.TestCase):
    def test_safetensors_aller_retour_et_manifeste(self):
        m = ChefNano(IDS, "micro-2x32", graine=1)
        chef = Chef(m, {"2": 1.3}, pool=POOL)
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "champion.safetensors")
            chef.sauver(c)
            P.ecrire_manifeste(d, [c])
            relu = Chef.charger(c)
            self.assertEqual(relu.m.executants, IDS)
            for k, v in m.etat_poids().items():
                self.assertTrue(np.allclose(relu.m.p[k].v, v, atol=1e-6), k)
            self.assertEqual(P.verifier_manifeste(d), [])
            with open(c, "r+b") as f:
                f.seek(-4, 2)
                f.write(b"\x00\x00\x80\x7f")
            self.assertTrue(P.verifier_manifeste(d))
            with open(c, "rb") as f:  # lisible par n'importe quel outil safetensors : en-tête JSON
                n = int.from_bytes(f.read(8), "little")
                self.assertIn("b0.A_log", json.loads(f.read(n)))


class Apprentissage(unittest.TestCase):
    def test_un_petit_chef_apprend_et_reste_souverain(self):
        ex = donnees.exemples(IDS, avec_journal=False)
        m = ChefNano(IDS, "micro-2x32", graine=0)
        info = entrainement.entrainer(m, ex, [e["tache"] for e in ex], rapide=True)
        self.assertLess(info["imitation_kl"]["perte_fin"], info["imitation_kl"]["perte_debut"])
        self.assertLess(info["jepa"]["pred_fin"], info["jepa"]["pred_debut"])
        chef = Chef(m, info["etalonnage"], pool=POOL)
        mes = banc.mesurer(chef, n_par_famille=8)
        self.assertGreater(mes["reussite_attendue"], 0.6)
        self.assertEqual(mes["appels_payants"], 0)
        for t in donnees.epreuve(5):
            self.assertIn(chef.decider(t["tache"])["choix"], PERMIS)

    def test_le_doute_declenche_un_essai_jamais_un_arret(self):
        chef = Chef(ChefNano(IDS, "micro-2x32"), seuil_abstention=1.01, pool=POOL)
        d = chef.decider("tâche floue")
        self.assertTrue(d["incertain"])
        self.assertEqual(d["forme"], "meilleur_de_n")
        self.assertNotIn("abstention", d)
        self.assertEqual(d["juge"], "amadeus")


@unittest.skipUnless(os.path.exists(os.path.join(DOSSIER_POIDS, "MANIFESTE.json")), "pas encore de champion")
class Champion(unittest.TestCase):
    def test_poids_intacts(self):
        self.assertEqual(P.verifier_manifeste(DOSSIER_POIDS), [])

    def test_le_banc_versionne_se_reproduit(self):
        with open(banc.RESULTAT, encoding="utf-8") as f:
            attendu = json.load(f)["chef"]
        chef = Chef.charger(os.path.join(DOSSIER_POIDS, "champion.safetensors"))
        self.assertEqual(principes.verifier_pool(chef.m.executants, POOL), [])
        obtenu = banc.mesurer(chef)
        for k in ("reussite_attendue", "reussite_profondeur_complete", "bon_executant_choisi"):
            self.assertAlmostEqual(obtenu[k], attendu[k], delta=0.02, msg=k)
        self.assertEqual(obtenu["appels_payants"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
