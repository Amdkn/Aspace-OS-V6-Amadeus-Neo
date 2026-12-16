"""Découpage en jetons du chef d'orchestre : mots et trigrammes hachés, sans vocabulaire appris.

Chaque mot (minuscules, accents gardés) donne un jeton ; un mot inconnu reste reconnaissable par ses
trigrammes de lettres, ajoutés après lui. Le hachage blake2b est stable d'une machine à l'autre, donc
les poids restent valables partout. Les nombres sont ramenés à leur forme (« 999 » devient « #3 »),
puisque c'est la nature de la demande qui compte pour router, pas la valeur.
"""
import hashlib
import re

import numpy as np

from neo.r04.encoder import DIM as DIM_TRAITS
from neo.r04.encoder import HashingEncoder

VOCAB = 2048
LONGUEUR = 40
PAD, DEBUT = 0, 1
_MOT = re.compile(r"[\w']+|[^\w\s]", re.UNICODE)


def _h(s):
    return 2 + int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=4).digest(), "little") % (VOCAB - 2)


def jetons(texte, longueur=LONGUEUR, trigrammes=True):
    out = [DEBUT]
    for m in _MOT.findall(texte.lower()):
        if m.isdigit():
            m = "#%d" % min(len(m), 6)
        out.append(_h("m:" + m))
        if trigrammes and len(m) > 4:
            b = "<%s>" % m
            out.extend(_h("t:" + b[i:i + 3]) for i in range(0, len(b) - 2, 3))
    return out[:longueur]


def lot(textes, longueur=LONGUEUR):
    """Lot rembourré à droite : (ids, longueurs). Le SSM est causal, la lecture se fait au dernier
    jeton réel de chaque demande."""
    seqs = [jetons(t, longueur) for t in textes]
    n = max(len(s) for s in seqs)
    ids = [[*s, *([PAD] * (n - len(s)))] for s in seqs]
    return ids, [len(s) for s in seqs]


_ENC = HashingEncoder(DIM_TRAITS)


def traits(textes, etats=None):
    """Mémoire lexicale (mots, paires de mots, trigrammes) et état de mission (données privées, tests,
    domaine, saga), dans le même espace que NEO-R04 : la voie « large » à côté de la voie « profonde »
    du SSM. C'est elle qui fait router le chef sur la mission, pas seulement sur la phrase."""
    etats = etats or [None] * len(textes)
    x = np.zeros((len(textes), DIM_TRAITS))
    for j, (t, e) in enumerate(zip(textes, etats)):
        for i, v in _ENC.encode(t, e).items():
            x[j, i] = v
    return x
