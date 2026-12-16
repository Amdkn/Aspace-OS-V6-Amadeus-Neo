"""Encodage d'une tâche en vecteur creux.

Fugu lit l'état caché d'un modèle de base à l'un des premiers jetons. NEO-R04 commence sans modèle de
base : un hachage de mots, de paires de mots et de trigrammes de caractères, plus l'état de la mission
(données privées, tests disponibles, domaine, longueur). C'est déterministe, local et sans dépendance.
`OllamaEncoder` branche un modèle d'embeddings local quand il est là ; sinon on retombe sur le hachage.
"""
import hashlib
import json
import math
import re
import urllib.request

DIM = 512
DOMAINES = ("calcul", "code", "redaction", "recherche", "raisonnement", "donnees", "creation", "mission")
_MOT = re.compile(r"[\wàâäéèêëîïôöùûüç'-]+", re.IGNORECASE)


def _h(s, dim):
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big") % dim


def etat_vers_traits(etat):
    """Traits de l'état de mission : c'est ce qui fait router Neo sur la mission, pas seulement le texte."""
    etat = etat or {}
    traits = {}
    if etat.get("prive"):
        traits["etat:prive"] = 1.0
    if etat.get("a_tests"):
        traits["etat:a_tests"] = 1.0
    if etat.get("critique"):
        traits["etat:critique"] = 1.0
    dom = etat.get("domaine")
    if dom in DOMAINES:
        traits["domaine:" + dom] = 1.0
    for k in ("saga", "phase"):
        if etat.get(k):
            traits["%s:%s" % (k, etat[k])] = 0.5
    return traits


class HashingEncoder:
    nom = "hachage-v1"

    def __init__(self, dim=DIM):
        self.dim = dim

    def encode(self, texte, etat=None):
        mots = [m.lower() for m in _MOT.findall(texte or "")]
        brut = {}
        for m in mots:
            brut["m:" + m] = brut.get("m:" + m, 0.0) + 1.0
        for a, b in zip(mots, mots[1:]):
            brut["b:%s_%s" % (a, b)] = brut.get("b:%s_%s" % (a, b), 0.0) + 0.5
        t = " " + " ".join(mots) + " "
        for i in range(len(t) - 2):
            brut["c:" + t[i:i + 3]] = brut.get("c:" + t[i:i + 3], 0.0) + 0.2
        for ch in texte or "":
            if ch.isdigit() or ch in "+-*/=^%":
                brut["sym:" + ("chiffre" if ch.isdigit() else ch)] = brut.get("sym:" + ("chiffre" if ch.isdigit() else ch), 0.0) + 0.3
        x = {}
        for k, v in brut.items():
            i = _h(k, self.dim - 64)  # les 64 dernières cases sont réservées à l'état de mission
            x[i] = x.get(i, 0.0) + v
        n = math.sqrt(sum(v * v for v in x.values())) or 1.0
        x = {i: v / n for i, v in x.items()}
        lg = min(len(mots), 400)
        x[self.dim - 64] = math.log1p(lg) / 6.0
        for k, v in etat_vers_traits(etat).items():
            i = self.dim - 63 + _h(k, 63)
            x[i] = x.get(i, 0.0) + v
        return x


class OllamaEncoder:
    """Embeddings d'un modèle local servi par Ollama, projetés dans le même espace creux.
    Retombe sur le hachage si Ollama ne répond pas : le routeur ne dépend jamais d'un service."""
    nom = "ollama"

    def __init__(self, modele="nomic-embed-text", hote="http://localhost:11434", dim=DIM, delai=10):
        self.modele, self.hote, self.dim, self.delai = modele, hote, dim, delai
        self.repli = HashingEncoder(dim)

    def encode(self, texte, etat=None):
        try:
            req = urllib.request.Request(self.hote + "/api/embed", data=json.dumps(
                {"model": self.modele, "input": texte}).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.delai) as r:
                vec = json.loads(r.read())["embeddings"][0]
        except Exception:
            return self.repli.encode(texte, etat)
        x = {}
        for j, v in enumerate(vec):
            i = _h("e:%d" % j, self.dim - 64)
            x[i] = x.get(i, 0.0) + v
        n = math.sqrt(sum(v * v for v in x.values())) or 1.0
        x = {i: v / n for i, v in x.items()}
        base = self.repli.encode("", etat)
        for i, v in base.items():
            if i >= self.dim - 64:
                x[i] = v
        return x
