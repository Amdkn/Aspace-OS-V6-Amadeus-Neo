"""Le monde latent du chef d'orchestre : JEPA avec la régularisation de LeJEPA.

JEPA (Joint Embedding Predictive Architecture, LeCun) : au lieu de reconstruire des mots, le chef
apprend à prédire, dans son propre espace latent, la représentation de la demande entière à partir
d'une vue partielle (jetons masqués). Il apprend ainsi ce qui compte dans une demande, sans étiquette.

La spec AMADEUS prévoyait un encodeur cible EMA avec garde contre l'effondrement. LeJEPA (Balestriero et
LeCun, novembre 2025) remplace ces artifices par une seule régularisation, SIGReg : pousser les
représentations vers une gaussienne isotrope, mesurée sur des projections aléatoires à une dimension
par le test d'Epps-Pulley (écart entre fonction caractéristique empirique et celle de N(0, 1)). Pas
d'EMA, pas d'arrêt de gradient, un seul hyperparamètre. C'est la version retenue ici.
"""
import numpy as np

from . import autograd as ag
from .jetons import DEBUT, PAD

T_POINTS = np.linspace(0.25, 3.0, 12)
POIDS_T = np.exp(-T_POINTS ** 2 / 2) * (T_POINTS[1] - T_POINTS[0])


def sigreg(z, rnd, projections=32):
    """Statistique d'Epps-Pulley moyenne sur des directions aléatoires : 0 pour une gaussienne isotrope."""
    d = z.shape[1]
    a = rnd.standard_normal((d, projections))
    a /= np.linalg.norm(a, axis=0, keepdims=True)
    s = z @ ag.T(a, requiert=False)                                   # (B, P)
    ts = s.reshape(s.shape[0], s.shape[1], 1) * ag.T(T_POINTS, requiert=False)
    re = ts.cos().mean(axis=0) - np.exp(-T_POINTS ** 2 / 2)          # (P, T)
    im = ts.sin().mean(axis=0)
    return ((re * re + im * im) * POIDS_T).sum(axis=1).mean() * 2.0


def vue_masquee(ids, longueurs, rnd, taux=0.35):
    """Vue de contexte : des jetons de la demande remplacés par le jeton vide (le premier reste)."""
    ids = np.array(ids)
    for b, n in enumerate(longueurs):
        for t in range(1, n):
            if rnd.random() < taux:
                ids[b, t] = PAD
        ids[b, 0] = DEBUT
    return ids


def perte(modele, ids, longueurs, rnd, lam=0.5):
    """Perte LeJEPA : prédiction latente (vue masquée -> demande entière) + λ·SIGReg sur les deux vues."""
    s = modele.sorties[-1]
    cible = modele.encoder(ids, longueurs)[s]
    ctx = modele.encoder(vue_masquee(ids, longueurs, rnd), longueurs)[s]
    pred = modele.predire_latent(ctx)
    diff = pred - cible
    l_pred = (diff * diff).mean()
    l_reg = (sigreg(cible, rnd) + sigreg(ctx, rnd)) * 0.5
    return l_pred + l_reg * lam, float(l_pred.v), float(l_reg.v)
