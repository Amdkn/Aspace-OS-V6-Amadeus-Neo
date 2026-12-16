"""Entraînement du chef d'orchestre, en cinq phases, toutes locales et gratuites.

1. JEPA (LeJEPA) : le chef apprend seul la structure des demandes, sans étiquette.
2. Imitation KL (étape 1 de Fugu) : chaque sortie apprend la distribution douce softmax(score/τ) des
   exécutants, et la valeur attendue ; les verdicts d'Amadeus pèsent plus que l'amorce.
3. GRPO (comme le Conductor de Fugu Ultra, sans terme KL) : pour chaque demande, un groupe de flux
   (exécutant, forme) est tiré de la politique ; l'avantage de chacun est sa récompense moins la moyenne
   du groupe, divisée par l'écart-type. Récompense simulée tant qu'Amadeus n'a pas jugé assez.
4. Étalonnage : une température par sortie, pour que la confiance annoncée colle à la réussite.
5. sep-CMA-ES sur les valeurs singulières (étape 2 de Fugu) : on décompose W = U·diag(σ)·Vᵀ pour la
   tête finale et la projection de sortie du dernier bloc, et la stratégie évolutionnaire ne règle que
   les échelles de σ, sur la récompense de bout en bout.
"""
import time

import numpy as np

from neo.r04 import sepcma

from . import autograd as ag
from . import jepa
from .donnees import cible_douce, recompense_simulee
from .jetons import lot, traits
from .modele import FORMES


def _lots(n, taille, rnd):
    idx = rnd.permutation(n)
    return [idx[i:i + taille] for i in range(0, n, taille)]


def phase_jepa(m, textes, epoques=4, taille=32, lr=3e-3, graine=0, lam=2.0):
    rnd = np.random.default_rng(graine)
    opt = ag.Adam(m.parametres(), lr=lr)
    hist = []
    for _ in range(epoques):
        for b in _lots(len(textes), taille, rnd):
            ids, lg = lot([textes[i] for i in b])
            loss, lp, lr_ = jepa.perte(m, ids, lg, rnd, lam)
            loss.retropropager()
            opt.pas()
            hist.append((lp, lr_))
    return {"pred_debut": round(hist[0][0], 4), "pred_fin": round(hist[-1][0], 4),
            "sigreg_debut": round(hist[0][1], 4), "sigreg_fin": round(hist[-1][1], 4), "pas": len(hist)}


def perte_supervisee(m, ex, tau=0.1):
    ids, lg = lot([e["tache"] for e in ex])
    reps = m.encoder(ids, lg, traits([e["tache"] for e in ex], [e.get("etat") for e in ex]))
    cible = np.array([cible_douce(e["scores"], tau) for e in ex])
    val = np.array([[max(e["scores"])] for e in ex])
    w = np.array([e["poids"] for e in ex])
    w = ag.T(w / w.sum(), requiert=False)
    tot = None
    for s, r in reps.items():
        o = m.tetes(r, s)
        kl = -(o["executant"].log_softmax() * cible).sum(axis=1)
        v = o["valeur"].sigmoid()
        bce = -((v.log() * val) + ((1 - v).log() * (1 - val))).sum(axis=1)
        l = ((kl + bce * 0.5) * w).sum()
        tot = l if tot is None else tot + l
    return tot * (1.0 / len(reps))


ABANDON_PROFOND = 0.5


def phase_kl(m, ex, epoques=30, taille=32, lr=3e-3, graine=0):
    rnd = np.random.default_rng(graine)
    m.abandon = ABANDON_PROFOND
    opt = ag.Adam(m.parametres(), lr=lr)
    hist = []
    for _ in range(epoques):
        for b in _lots(len(ex), taille, rnd):
            loss = perte_supervisee(m, [ex[i] for i in b])
            loss.retropropager()
            opt.pas()
            hist.append(float(loss.v))
    m.abandon = 0.0
    return {"perte_debut": round(hist[0], 4), "perte_fin": round(hist[-1], 4), "pas": len(hist),
            "abandon_voie_profonde": ABANDON_PROFOND}


def phase_grpo(m, ex, iterations=20, groupe=6, taille=32, lr=1e-3, graine=0):
    rnd = np.random.default_rng(graine)
    opt = ag.Adam(m.parametres(), lr=lr)
    moy = []
    for _ in range(iterations):
        for b in _lots(len(ex), taille, rnd):
            lot_ex = [ex[i] for i in b]
            ids, lg = lot([e["tache"] for e in lot_ex])
            reps = m.encoder(ids, lg, traits([e["tache"] for e in lot_ex], [e.get("etat") for e in lot_ex]))
            tot = None
            for s, r in reps.items():
                o = m.tetes(r, s)
                lpe, lpf = o["executant"].log_softmax(), o["forme"].log_softmax()
                pe, pf = np.exp(lpe.v), np.exp(lpf.v)
                Ae, Af = np.zeros_like(pe), np.zeros_like(pf)
                for j, e in enumerate(lot_ex):
                    tirs = [(rnd.choice(m.K, p=pe[j] / pe[j].sum()), rnd.choice(len(FORMES), p=pf[j] / pf[j].sum()))
                            for _ in range(groupe)]
                    rec = np.array([recompense_simulee(e["scores"], a, FORMES[f]) for a, f in tirs])
                    adv = (rec - rec.mean()) / (rec.std() + 1e-6)
                    for (a, f), av in zip(tirs, adv):
                        Ae[j, a] += av * e["poids"] / groupe
                        Af[j, f] += av * e["poids"] / groupe
                    if s == m.sorties[-1]:
                        moy.append(rec.mean())
                l = -((lpe * Ae).sum() + (lpf * Af).sum()) * (1.0 / len(lot_ex))
                tot = l if tot is None else tot + l
            tot.retropropager()
            opt.pas()
    k = max(1, len(moy) // 5)
    return {"recompense_debut": round(float(np.mean(moy[:k])), 4), "recompense_fin": round(float(np.mean(moy[-k:])), 4),
            "nature": "récompense simulée (banc NEO-R04) tant que les verdicts manquent"}


def sorties_brutes(m, ex, taille=64):
    """Logits par sortie, sans gradient : {sortie: (executant, forme, valeur)}."""
    out = {s: ([], [], []) for s in m.sorties}
    for i in range(0, len(ex), taille):
        b = ex[i:i + taille]
        ids, lg = lot([e["tache"] for e in b])
        for s, r in m.encoder(ids, lg, traits([e["tache"] for e in b], [e.get("etat") for e in b])).items():
            o = m.tetes(r, s)
            out[s][0].append(o["executant"].v)
            out[s][1].append(o["forme"].v)
            out[s][2].append(o["valeur"].v)
    return {s: tuple(np.concatenate(x) for x in v) for s, v in out.items()}


def _softmax(x, T=1.0):
    z = x / T
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def phase_etalonnage(m, ex):
    """Température par sortie minimisant le Brier entre la confiance et la réussite attendue."""
    brut = sorties_brutes(m, ex)
    S = np.array([e["scores"] for e in ex])
    temps = {}
    for s, (le, _, _) in brut.items():
        meilleure = None
        for T in np.exp(np.linspace(np.log(0.2), np.log(5.0), 41)):
            p = _softmax(le, T)
            conf = p.max(axis=1)
            reussite = S[np.arange(len(ex)), p.argmax(axis=1)]
            brier = float(((conf - reussite) ** 2).mean())
            if meilleure is None or brier < meilleure[0]:
                meilleure = (brier, float(T))
        temps[s] = round(meilleure[1], 4)
    return temps


def _note_flux(le, lf, ex):
    a, f = le.argmax(axis=1), lf.argmax(axis=1)
    return float(np.mean([recompense_simulee(e["scores"], int(a[j]), FORMES[int(f[j])]) for j, e in enumerate(ex)]))


def phase_es(m, ex, generations=25, graine=0):
    """Étape 2 de Fugu : sep-CMA-ES sur les échelles des valeurs singulières."""
    s = m.sorties[-1]
    dernier = m.L - 1
    ids, lg = lot([e["tache"] for e in ex])
    x = _entree_dernier_bloc(m, ids, lg)
    W_out = m.p["b%d.W_out" % dernier]
    W_t = m.p["s%d.W" % s]
    U1, S1, V1 = np.linalg.svd(W_out.v, full_matrices=False)
    U2, S2, V2 = np.linalg.svd(W_t.v, full_matrices=False)
    n1 = len(S1)
    lec = (np.arange(len(lg)), np.asarray(lg) - 1)
    lex = m.voie_large(traits([e["tache"] for e in ex], [e.get("etat") for e in ex]))

    def evaluer(echelles):
        W_out.v = (U1 * (S1 * np.asarray(echelles[:n1]))) @ V1
        W_t.v = (U2 * (S2 * np.asarray(echelles[n1:]))) @ V2
        h = m.bloc(dernier, x, x.shape[1])
        r = ag.rmsnorm(h, m.p["s%d.norme" % s])[lec]
        r.large = lex
        o = m.tetes(r, s)
        return _note_flux(o["executant"].v, o["forme"].v, ex)

    x0 = [1.0] * (n1 + len(S2))
    avant = evaluer(x0)
    meilleur, note, _ = sepcma.optimiser(evaluer, x0, sigma0=0.05, generations=generations, graine=graine)
    if note > avant:
        evaluer(meilleur)
    else:
        evaluer(x0)
        note = avant
    return {"note_avant": round(avant, 4), "note_apres": round(note, 4), "dimensions": len(x0)}


def _entree_dernier_bloc(m, ids, lg):
    ids = np.asarray(ids)
    x = ag.T(m.p["emb"].v[ids], requiert=False)
    for i in range(m.L - 1):
        x = ag.T(m.bloc(i, x, ids.shape[1]).v, requiert=False)
    return x


def entrainer(m, ex, textes_jepa, rapide=False, graine=0, journal_progres=None):
    t0 = time.time()
    f = 0.25 if rapide else 1.0
    info = {"config": m.nom_config, "parametres": m.nb_parametres(),
            "parametres_hors_embedding": m.nb_parametres(sans_embedding=True), "exemples": len(ex)}
    etapes = [
        ("jepa", lambda: phase_jepa(m, textes_jepa, epoques=max(1, int(6 * f)), graine=graine)),
        ("imitation_kl", lambda: phase_kl(m, ex, epoques=max(2, int(30 * f)), graine=graine)),
        ("grpo", lambda: phase_grpo(m, ex, iterations=max(2, int(24 * f)), graine=graine)),
        ("sep_cma_es", lambda: phase_es(m, ex, generations=max(3, int(25 * f)), graine=graine)),
        ("etalonnage", lambda: phase_etalonnage(m, ex)),
    ]
    for nom, fn in etapes:
        t = time.time()
        info[nom] = fn()
        if journal_progres:
            journal_progres("%s : %.0f s" % (nom, time.time() - t))
    info["duree_s"] = round(time.time() - t0, 1)
    return info
