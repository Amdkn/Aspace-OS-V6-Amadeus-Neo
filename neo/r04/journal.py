"""Le journal des décisions de NEO-R04 : en ajout seul, chaîné, local.

Chaque routage, chaque exécution et chaque verdict d'Amadeus y est une ligne JSON dont l'empreinte
couvre la précédente (même règle que journal/ledger.py, ADR 0028). Il reste sur la machine d'Amadeus
(données privées en local) : par défaut ~/.aspace/neo-r04/decisions.jsonl, ou NEO_R04_JOURNAL.
Acteurs : `neo-r04` pour le routeur, `amadeus` pour le propriétaire seul (ADR 0013).
"""
import datetime
import hashlib
import json
import os

ACTEURS = ("neo-r04", "amadeus")
TYPES = ("decision", "execution", "verdict")


def chemin_par_defaut():
    return os.environ.get("NEO_R04_JOURNAL") or os.path.join(os.path.expanduser("~"), ".aspace", "neo-r04", "decisions.jsonl")


def _canon(d):
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def lire(chemin=None):
    chemin = chemin or chemin_par_defaut()
    if not os.path.exists(chemin):
        return []
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def ajouter(acteur, type_, contenu, chemin=None, maintenant=None):
    if acteur not in ACTEURS or type_ not in TYPES:
        raise ValueError("acteur ou type inconnu : %s / %s" % (acteur, type_))
    chemin = chemin or chemin_par_defaut()
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    lignes = lire(chemin)
    prev = lignes[-1]["hash"] if lignes else "0" * 64
    ts = maintenant or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ev = {"seq": len(lignes) + 1, "ts": ts, "acteur": acteur, "type": type_, "contenu": contenu, "prev": prev}
    ev["hash"] = hashlib.sha256(_canon(ev).encode("utf-8")).hexdigest()
    with open(chemin, "a", encoding="utf-8") as f:
        f.write(_canon(ev) + "\n")
    return ev


def verifier(chemin=None):
    """Retourne la liste des erreurs (vide si la chaîne est intacte)."""
    erreurs, prev = [], "0" * 64
    for i, ev in enumerate(lire(chemin), 1):
        h = ev.get("hash")
        corps = {k: v for k, v in ev.items() if k != "hash"}
        if ev.get("seq") != i:
            erreurs.append("ligne %d : numérotation rompue" % i)
        if ev.get("prev") != prev:
            erreurs.append("ligne %d : chaîne rompue" % i)
        if hashlib.sha256(_canon(corps).encode("utf-8")).hexdigest() != h:
            erreurs.append("ligne %d : empreinte fausse (ligne modifiée)" % i)
        if ev.get("acteur") not in ACTEURS or ev.get("type") not in TYPES:
            erreurs.append("ligne %d : acteur ou type inconnu" % i)
        prev = h
    return erreurs


def etiquettes(chemin=None):
    """Les verdicts d'Amadeus deviennent des étiquettes d'entraînement : c'est lui qui juge,
    jamais un fournisseur sur son propre travail."""
    decisions, sortie = {}, []
    for ev in lire(chemin):
        if ev["type"] == "decision":
            decisions[ev["contenu"]["id"]] = ev["contenu"]
        elif ev["type"] == "verdict" and ev["acteur"] == "amadeus":
            v = ev["contenu"]
            d = decisions.get(v["decision"])
            if not d:
                continue
            scores = {d["choisi"]: 1.0 if v["juste"] else 0.0}
            if v.get("meilleur"):
                scores[v["meilleur"]] = 1.0
            sortie.append({"tache": d["tache"], "etat": d.get("etat", {}), "scores": scores, "source": "verdict:%d" % ev["seq"]})
    return sortie
