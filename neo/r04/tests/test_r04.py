"""Preuves de NEO-R04, le routeur souverain d'Amadeus Neo.

Exécution : python3 -I neo/r04/tests/test_r04.py
Régénérer la preuve du banc : python3 -I neo/r04/tests/test_r04.py --write-evidence
Sans ce drapeau, le test vérifie que la preuve versionnée est identique au calcul (déterminisme).
"""
import json
import os
import random
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(os.path.dirname(ICI)))
sys.path.insert(0, RACINE)

from neo.r04 import banc, conductor, journal, policy, sepcma, workers  # noqa: E402
from neo.r04 import router as R  # noqa: E402
from neo.r04.encoder import HashingEncoder  # noqa: E402
from neo.r04.head import TeteSelection  # noqa: E402

ECRIRE = "--write-evidence" in sys.argv
if ECRIRE:
    sys.argv.remove("--write-evidence")

POOL = R.charger_pool()
IDS = [e["id"] for e in POOL]
_TETE = None


def tete():
    global _TETE
    if _TETE is None:
        _TETE, _ = R.entrainer(banc.amorce(), IDS, [e.get("cout", 0) for e in POOL])
    return _TETE


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.j = os.path.join(self.tmp.name, "decisions.jsonl")
        self.rt = R.Routeur(pool=POOL, tete=tete(), chemin_journal=self.j)

    def tearDown(self):
        self.tmp.cleanup()


class Apprentissage(unittest.TestCase):
    def test_sepcma_optimise(self):
        cible = [0.5, -1.0, 2.0, 0.0]
        best, note, _ = sepcma.optimiser(lambda t: -sum((a - b) ** 2 for a, b in zip(t, cible)),
                                         [0.0] * 4, sigma0=0.5, generations=120, graine=1)
        self.assertGreater(note, -0.01)

    def test_kl_apprend_le_bon_executant(self):
        enc = HashingEncoder()
        donnees = [(enc.encode("trie la liste %d" % i), [0.1, 0.9]) for i in range(10)] + \
                  [(enc.encode("rédige un poème %d" % i), [0.9, 0.1]) for i in range(10)]
        t = TeteSelection(["a", "b"], enc.dim)
        pertes = t.entrainer_kl(donnees, tau=0.1, epoques=30)
        self.assertLess(pertes[-1], pertes[0] / 5)
        p = t.probabilites(enc.encode("trie la liste 99"))
        self.assertGreater(p[1], 0.8)

    def test_regler_es_ne_degrade_jamais(self):
        enc = HashingEncoder()
        donnees = [(enc.encode("calcule %d" % i), [1.0, 0.0]) for i in range(8)]
        t = TeteSelection(["a", "b"], enc.dim)
        t.entrainer_kl(donnees, epoques=5)
        avant, apres = t.regler_es(donnees, generations=10)
        self.assertGreaterEqual(apres, avant)

    def test_tete_en_format_ouvert(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "tete.json")
            tete().sauver(c)
            t2 = TeteSelection.charger(c)
            x = HashingEncoder().encode("Calcule 3 * 4")
            self.assertEqual([round(v, 9) for v in tete().logits(x)], [round(v, 9) for v in t2.logits(x)])


class Souverainete(Base):
    def test_local_par_defaut_et_jamais_payant(self):
        for t in banc.taches("epreuve", 5, 3):
            d = self.rt.router(t["tache"], {}, journaliser=False)
            self.assertEqual(d["palier"], "local")
            self.assertFalse(self.rt.par_id[d["choisi"]].get("payant"))

    def test_payant_meme_actif_exige_le_go(self):
        pool = [dict(e, actif=True) for e in POOL]
        ok, raisons = policy.eligibles(pool, {}, "frontiere")
        self.assertEqual(ok, [])
        self.assertIn("payant", raisons["frontiere-escalade"])
        self.assertIn("comparaison", raisons["comparaison-sakana-fugu"])
        ok, _ = policy.eligibles(pool, {}, "frontiere", autoriser_payant=True)
        self.assertEqual([e["id"] for e in ok], ["frontiere-escalade"])

    def test_prive_reste_local(self):
        pool = [dict(e, actif=True) for e in POOL]
        for p in policy.PALIERS[1:]:
            ok, _ = policy.eligibles(pool, {"prive": True}, p, autoriser_payant=True)
            self.assertEqual(ok, [])
        self.assertEqual(policy.apres_incident({"type": "delai", "mesure": 130}, "local", {"prive": True})[0], "meme_palier")

    def test_refus_change_de_fournisseur_sans_monter(self):
        action, palier, _ = policy.apres_incident({"type": "refus"}, "local", {})
        self.assertEqual((action, palier), ("autre_fournisseur", "local"))

    def test_pas_d_escalade_sans_mesure(self):
        self.assertEqual(policy.apres_incident({"type": "delai"}, "local", {})[0], "arreter")
        self.assertEqual(policy.apres_incident({"type": "impression"}, "local", {})[0], "arreter")
        self.assertEqual(policy.apres_incident({"type": "delai", "mesure": 121}, "local", {})[:2],
                         ("monter", "distant_gratuit"))

    def test_execution_reroute_sur_incident_et_coupe_circuit(self):
        appels = []

        def faux(ex, consigne, delai):
            appels.append(ex["id"])
            return {"statut": "indisponible", "sortie": "", "detail": "simulé", "duree_s": 0.0}

        d = self.rt.executer("Rédige un message pour la saga S03", {}, appel=faux)
        self.assertTrue(all(self.rt.par_id[i]["palier"] == "local" for i in appels))
        self.assertLessEqual(len(appels), 4)
        self.assertTrue(any("arret" in e for e in d["execution"]["etapes"]))

    def test_outil_calcul_reel(self):
        r = workers.executer(self.rt.par_id["outil-calcul"], "Calcule 12 * 7 + 3")
        self.assertEqual((r["statut"], r["sortie"]), ("ok", "87"))
        self.assertEqual(workers.executer(self.rt.par_id["outil-calcul"], "__import__('os')")["statut"], "erreur")


class ChefDOrchestre(Base):
    def test_flux_valides_et_courts(self):
        rnd = random.Random(5)
        fournisseur = lambda i: self.rt.par_id[i].get("fournisseur")
        for t in banc.taches("epreuve", 4, 9):
            etat = rnd.choice([{}, {"a_tests": True}, {"critique": True}])
            f = self.rt.router(t["tache"], etat, journaliser=False)["flux"]
            self.assertTrue(conductor.valider_flux(f, IDS, fournisseur), f)
            self.assertLessEqual(len(f["etapes"]), conductor.MAX_ETAPES)
            self.assertEqual(f["juge_final"], "amadeus")

    def test_aucun_fournisseur_ne_se_note(self):
        f = self.rt.router("Écris une fonction Python qui trie le registre", {"a_tests": True}, journaliser=False)["flux"]
        self.assertEqual(f["forme"], "producteur_verificateur")
        p = [self.rt.par_id[s["executant"]]["fournisseur"] for s in f["etapes"]]
        self.assertNotEqual(p[0], p[1])

    def test_recompense_publiee(self):
        f = {"forme": "seul", "etapes": [{"n": 1, "sous_tache": "x", "executant": "local-code", "acces": []}]}
        self.assertEqual(conductor.recompense(f, IDS, True), 1.0)
        self.assertEqual(conductor.recompense(f, IDS, False), 0.5)
        self.assertEqual(conductor.recompense({"etapes": []}, IDS, True), 0.0)
        mauvais = {"etapes": [{"n": 1, "sous_tache": "x", "executant": "local-code", "acces": [1]}]}
        self.assertEqual(conductor.recompense(mauvais, IDS, True), 0.0)


class Journal(Base):
    def test_chaine_verdicts_et_etiquettes(self):
        d = self.rt.router("Traduis la note sur la Bible MAS en anglais", {})
        R.juger(d["id"], False, meilleur="local-general", chemin_journal=self.j)
        self.assertEqual(journal.verifier(self.j), [])
        et = journal.etiquettes(self.j)
        self.assertEqual(len(et), 1)
        self.assertEqual(et[0]["scores"]["local-general"], 1.0)

    def test_falsification_detectee(self):
        self.rt.router("Résume la revue 12WY", {})
        self.rt.router("Calcule 3 + 4", {})
        with open(self.j, encoding="utf-8") as f:
            lignes = f.read().splitlines()
        ev = json.loads(lignes[0])
        ev["contenu"]["choisi"] = "frontiere-escalade"
        lignes[0] = json.dumps(ev)
        with open(self.j, "w", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
        self.assertTrue(journal.verifier(self.j))

    def test_seul_amadeus_juge(self):
        with self.assertRaises(ValueError):
            journal.ajouter("gpt", "verdict", {}, self.j)


class Banc(unittest.TestCase):
    def test_routeur_bat_le_meilleur_executant_seul(self):
        res = banc.executer_banc()
        r = res["reussite_attendue"]
        self.assertGreater(r["neo_r04"], r["meilleur_executant_seul"]["valeur"] + 0.1)
        self.assertEqual(res["appels_payants"], 0)
        if ECRIRE:
            banc.principal(ecrire=True)
        with open(banc.RESULTAT, encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(res)), "preuve versionnée à régénérer")


if __name__ == "__main__":
    unittest.main(verbosity=1)
