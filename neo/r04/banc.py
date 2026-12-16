"""Banc synthétique de NEO-R04 : la méthode Fugu tient-elle chez nous ?

Six familles de tâches, quatre exécutants locaux simulés dont les forces sont cachées au routeur
(table VERITE). L'amorce d'entraînement et le banc d'épreuve utilisent des formulations différentes.
On compare le routeur au meilleur exécutant unique, comme Sakana compare Fugu à ses modèles seuls.

Honnêteté : c'est une simulation. Elle prouve que la mécanique apprend à router à partir de jugements,
pas que les modèles locaux réels ont ces forces. La mesure réelle viendra des verdicts d'Amadeus
(`python3 -m neo.r04 juger`) une fois les modèles locaux installés.
"""
import json
import os
import random

ICI = os.path.dirname(os.path.abspath(__file__))
RESULTAT = os.path.join(ICI, "resultats", "banc-synthetique.json")

# Probabilité de réussite cachée de chaque exécutant par famille (hypothèse de simulation).
VERITE = {
    "outil-calcul":       {"calcul": 1.0, "code": 0.0, "raisonnement": 0.0, "redaction": 0.0, "resume": 0.0, "traduction": 0.0},
    "local-general":      {"calcul": 0.4, "code": 0.35, "raisonnement": 0.45, "redaction": 0.8, "resume": 0.8, "traduction": 0.75},
    "local-code":         {"calcul": 0.5, "code": 0.85, "raisonnement": 0.45, "redaction": 0.35, "resume": 0.4, "traduction": 0.3},
    "local-raisonnement": {"calcul": 0.7, "code": 0.55, "raisonnement": 0.8, "redaction": 0.4, "resume": 0.45, "traduction": 0.4},
}

SUJETS = ["la saga S03", "le site Madinat", "la revue 12WY", "le module Muse", "le registre V6",
          "la récolte YouTube", "le tableau Cubefarm", "les notebooks NotebookLM", "le journal V6", "la Bible MAS"]
LANGAGES = ["Python", "JavaScript", "SQL", "Bash", "TypeScript"]

GABARITS = {
    "entrainement": {
        "calcul": ["Calcule {a} * {b} + {c}", "Combien font {a} + {b} * {c} ?", "Évalue ({a} - {c}) / {b}"],
        "code": ["Écris une fonction {l} qui trie {s}", "Corrige le bug dans ce script {l} pour {s}",
                 "Ajoute un test unitaire {l} pour {s}"],
        "raisonnement": ["Démontre pourquoi {s} échoue si deux agents écrivent en même temps",
                         "Quelle est la cause logique la plus probable de la panne de {s} ?",
                         "Si A implique B et B implique C pour {s}, que peut-on conclure ?"],
        "redaction": ["Rédige un message clair pour présenter {s}", "Écris un paragraphe inspirant sur {s}",
                      "Rédige le plan d'un article sur {s}"],
        "resume": ["Résume en cinq lignes {s}", "Fais une synthèse des points clés de {s}",
                   "Donne l'essentiel de {s} en trois puces"],
        "traduction": ["Traduis en anglais la présentation de {s}", "Traduis ce passage sur {s} en espagnol",
                       "Mets en français la note sur {s}"],
    },
    "epreuve": {
        "calcul": ["Quel est le résultat de {a} + {b} - {c} ?", "Calcule {b} * {c}", "Donne {a} / {b} + {c}"],
        "code": ["Refactorise le code {l} de {s}", "Écris un script {l} qui exporte {s}",
                 "Pourquoi ce test {l} sur {s} échoue-t-il ? corrige la fonction"],
        "raisonnement": ["Explique logiquement pourquoi {s} se bloque en boucle",
                         "Prouve que l'ordre des étapes de {s} ne change pas le résultat",
                         "Déduis la contrainte cachée de {s} à partir de ces trois faits"],
        "redaction": ["Écris une lettre de présentation de {s}", "Rédige une annonce pour {s}",
                      "Écris l'introduction d'un document sur {s}"],
        "resume": ["Synthétise {s} pour Amadeus", "Résume les décisions prises sur {s}",
                   "Donne un résumé court de {s}"],
        "traduction": ["Traduis le guide de {s} en anglais", "Traduis en allemand le résumé de {s}",
                       "Traduis cette page sur {s}"],
    },
}


def taches(jeu, n_par_famille, graine):
    rnd = random.Random(graine)
    out = []
    for fam, gabs in GABARITS[jeu].items():
        for _ in range(n_par_famille):
            g = rnd.choice(gabs)
            t = g.format(a=rnd.randint(2, 999), b=rnd.randint(2, 99), c=rnd.randint(2, 99),
                         l=rnd.choice(LANGAGES), s=rnd.choice(SUJETS))
            out.append({"tache": t, "famille": fam})
    return out


def amorce(n_par_famille=14, graine=7):
    """Étiquettes d'amorce : mes a priori sur les forces des modèles locaux, en attendant les
    verdicts d'Amadeus, qui les remplacent dès qu'il juge."""
    return [{"tache": t["tache"], "etat": {}, "source": "amorce-claude",
             "scores": {e: VERITE[e][t["famille"]] for e in VERITE}} for t in taches("entrainement", n_par_famille, graine)]


def ecrire_amorce(chemin):
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("# Amorce NEO-R04 : a priori de Claude sur les modèles locaux, remplacés par les verdicts d'Amadeus.\n")
        for e in amorce():
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")


def executer_banc(n_par_famille=20, graine=11):
    from . import router as R
    pool = R.charger_pool()
    ids = [e["id"] for e in pool]
    etiq = amorce()
    tete, info = R.entrainer(etiq, ids, [e.get("cout", 0) for e in pool])
    rt = R.Routeur(pool=pool, tete=tete)
    epreuve = taches("epreuve", n_par_famille, graine)
    locaux = [e for e in VERITE]
    seul = {e: sum(VERITE[e][t["famille"]] for t in epreuve) / len(epreuve) for e in locaux}
    meilleur_seul = max(seul, key=seul.get)
    choix, payant, bien_classe = [], 0, 0
    for t in epreuve:
        d = rt.router(t["tache"], {}, journaliser=False)
        c = d["choisi"]
        choix.append(VERITE.get(c, {}).get(t["famille"], 0.0))
        payant += int(rt.par_id[c].get("payant", False))
        bien_classe += int(VERITE[c][t["famille"]] == max(VERITE[e][t["famille"]] for e in locaux))
    oracle = sum(max(VERITE[e][t["famille"]] for e in locaux) for t in epreuve) / len(epreuve)
    res = {
        "schema": "aspace.v6.neo-r04.banc.v1",
        "nature": "simulation : forces des exécutants cachées, formulations d'épreuve jamais vues",
        "taches_epreuve": len(epreuve),
        "entrainement": info,
        "reussite_attendue": {
            "neo_r04": round(sum(choix) / len(choix), 4),
            "meilleur_executant_seul": {"id": meilleur_seul, "valeur": round(seul[meilleur_seul], 4)},
            "oracle": round(oracle, 4),
            "chaque_executant_seul": {k: round(v, 4) for k, v in sorted(seul.items())},
        },
        "bon_executant_choisi": round(bien_classe / len(epreuve), 4),
        "appels_payants": payant,
    }
    return res


def principal(ecrire=False):
    res = executer_banc()
    if ecrire:
        os.makedirs(os.path.dirname(RESULTAT), exist_ok=True)
        with open(RESULTAT, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
    return res
