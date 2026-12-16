"""Les poids du chef d'orchestre, dans un format ouvert : safetensors, écrit et lu sans bibliothèque.

Format safetensors : 8 octets (taille de l'en-tête, petit-boutiste), un en-tête JSON (type, forme,
position de chaque tenseur, métadonnées), puis les données brutes en float32. Lisible par n'importe
quel outil du monde ouvert. Chaque fichier a son empreinte SHA-256 dans un manifeste à côté.
"""
import hashlib
import json
import os
import struct

import numpy as np


def ecrire(chemin, tenseurs, meta=None):
    en_tete, blocs, pos = {}, [], 0
    for nom in sorted(tenseurs):
        a = np.ascontiguousarray(np.asarray(tenseurs[nom], dtype="<f4"))
        b = a.tobytes()
        en_tete[nom] = {"dtype": "F32", "shape": list(a.shape), "data_offsets": [pos, pos + len(b)]}
        blocs.append(b)
        pos += len(b)
    if meta:
        en_tete["__metadata__"] = {k: str(v) for k, v in meta.items()}
    h = json.dumps(en_tete, separators=(",", ":"), sort_keys=True).encode("utf-8")
    h += b" " * ((8 - len(h) % 8) % 8)
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(struct.pack("<Q", len(h)))
        f.write(h)
        for b in blocs:
            f.write(b)
    return empreinte(chemin)


def lire(chemin):
    with open(chemin, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        en_tete = json.loads(f.read(n).decode("utf-8"))
        donnees = f.read()
    meta = en_tete.pop("__metadata__", {})
    out = {}
    for nom, info in en_tete.items():
        if info["dtype"] != "F32":
            raise ValueError("type non pris en charge : %s" % info["dtype"])
        a, b = info["data_offsets"]
        out[nom] = np.frombuffer(donnees[a:b], dtype="<f4").reshape(info["shape"]).astype(np.float64)
    return out, meta


def empreinte(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for morceau in iter(lambda: f.read(1 << 20), b""):
            h.update(morceau)
    return h.hexdigest()


def ecrire_manifeste(dossier, fichiers, extra=None):
    m = {"schema": "aspace.v6.neo-chef.manifeste.v1", "licence": "poids d'Amadeus, format ouvert safetensors",
         "fichiers": {os.path.basename(f): {"sha256": empreinte(f), "octets": os.path.getsize(f)} for f in fichiers}}
    if extra:
        m.update(extra)
    with open(os.path.join(dossier, "MANIFESTE.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return m


def verifier_manifeste(dossier):
    with open(os.path.join(dossier, "MANIFESTE.json"), encoding="utf-8") as f:
        m = json.load(f)
    erreurs = []
    for nom, info in m["fichiers"].items():
        c = os.path.join(dossier, nom)
        if not os.path.exists(c):
            erreurs.append("%s : absent" % nom)
        elif empreinte(c) != info["sha256"]:
            erreurs.append("%s : empreinte différente (poids modifiés hors manifeste)" % nom)
    return erreurs
