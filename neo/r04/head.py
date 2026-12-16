"""La tête de sélection de NEO-R04, sur la méthode publiée de Fugu.

Étape 1 (imitation) : sur des tâches vérifiables, chaque exécutant a un score de réussite moyen. Un
softmax à température τ en fait une distribution « douce » ; la tête apprend à l'imiter (perte KL).
Étape 2 (bout en bout) : comme Fugu ne règle que les valeurs singulières de quelques matrices, on
décompose la matrice de la tête (W = U Σ Vᵀ) et sep-CMA-ES ne règle que les échelles de Σ et les biais,
sur la récompense de bout en bout (réussite, moins le coût si un exécutant est payant).

La tête ne génère aucun texte : le choix est un produit de matrices, instantané.
"""
import json
import math
import random

from . import sepcma


def softmax(v, tau=1.0):
    m = max(v)
    e = [math.exp((x - m) / tau) for x in v]
    s = sum(e)
    return [x / s for x in e]


def cible_douce(scores, tau):
    """Les scores moyens des exécutants (0 à 1) deviennent la distribution cible de Fugu."""
    return softmax(scores, tau)


def _jacobi(A, iterations=100):
    """Valeurs et vecteurs propres d'une petite matrice symétrique (méthode de Jacobi)."""
    n = len(A)
    A = [row[:] for row in A]
    V = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(iterations):
        p, q, big = 0, 1, 0.0
        for i in range(n):
            for j in range(i + 1, n):
                if abs(A[i][j]) > big:
                    p, q, big = i, j, abs(A[i][j])
        if big < 1e-12:
            break
        th = 0.5 * math.atan2(2 * A[p][q], A[q][q] - A[p][p])
        c, s = math.cos(th), math.sin(th)
        for k in range(n):
            akp, akq = A[k][p], A[k][q]
            A[k][p], A[k][q] = c * akp - s * akq, s * akp + c * akq
        for k in range(n):
            apk, aqk = A[p][k], A[q][k]
            A[p][k], A[q][k] = c * apk - s * aqk, s * apk + c * aqk
        for k in range(n):
            vkp, vkq = V[k][p], V[k][q]
            V[k][p], V[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    return [A[i][i] for i in range(n)], V


class TeteSelection:
    def __init__(self, executants, dim, graine=0):
        self.executants = list(executants)
        self.L, self.dim = len(self.executants), dim
        rnd = random.Random(graine)
        self.W = [[rnd.gauss(0, 0.01) for _ in range(dim)] for _ in range(self.L)]
        self.b = [0.0] * self.L
        self.svd = None          # (U, sigma, V) une fois la tête décomposée
        self.echelles = None     # échelles des valeurs singulières réglées par sep-CMA-ES
        self.biais_es = [0.0] * self.L

    # --- calcul des scores -------------------------------------------------------------------
    def logits(self, x):
        if self.svd is None:
            return [sum(self.W[l][i] * v for i, v in x.items()) + self.b[l] for l in range(self.L)]
        U, sig, V = self.svd
        r = len(sig)
        proj = [sum(V[k][i] * v for i, v in x.items()) for k in range(r)]
        s = [sig[k] * self.echelles[k] * proj[k] for k in range(r)]
        return [sum(U[l][k] * s[k] for k in range(r)) + self.b[l] + self.biais_es[l] for l in range(self.L)]

    def probabilites(self, x):
        return softmax(self.logits(x))

    # --- étape 1 : imitation de la distribution douce (perte KL) -----------------------------
    def entrainer_kl(self, donnees, tau=0.1, epoques=40, pas=0.5, graine=0):
        """donnees : liste de (x creux, liste de scores alignée sur self.executants)."""
        rnd = random.Random(graine)
        ordre = list(range(len(donnees)))
        pertes = []
        for _ in range(epoques):
            rnd.shuffle(ordre)
            total = 0.0
            for j in ordre:
                x, scores = donnees[j]
                q = cible_douce(scores, tau)
                p = softmax(self.logits(x))
                total += sum(qi * math.log(max(qi, 1e-12) / max(pi, 1e-12)) for qi, pi in zip(q, p))
                for l in range(self.L):
                    g = p[l] - q[l]
                    if g == 0:
                        continue
                    row = self.W[l]
                    for i, v in x.items():
                        row[i] -= pas * g * v
                    self.b[l] -= pas * g
            pertes.append(total / max(1, len(donnees)))
        return pertes

    # --- étape 2 : valeurs singulières réglées par sep-CMA-ES --------------------------------
    def decomposer(self):
        """W = U Σ Vᵀ, calculée par la petite matrice W Wᵀ (L × L)."""
        G = [[sum(a * b for a, b in zip(self.W[i], self.W[j])) for j in range(self.L)] for i in range(self.L)]
        vals, vecs = _jacobi(G)
        ordre = sorted(range(self.L), key=lambda k: -vals[k])
        U, sig, V = [[0.0] * 0 for _ in range(self.L)], [], []
        cols = []
        for k in ordre:
            if vals[k] <= 1e-12:
                continue
            s = math.sqrt(vals[k])
            u = [vecs[l][k] for l in range(self.L)]
            v = [sum(u[l] * self.W[l][i] for l in range(self.L)) / s for i in range(self.dim)]
            cols.append(u)
            sig.append(s)
            V.append({i: c for i, c in enumerate(v) if abs(c) > 1e-9})
        U = [[cols[k][l] for k in range(len(cols))] for l in range(self.L)]
        self.svd = (U, sig, [self._dense(v) for v in V])
        self.echelles = [1.0] * len(sig)
        self.biais_es = [0.0] * self.L

    def _dense(self, v):
        d = [0.0] * self.dim
        for i, c in v.items():
            d[i] = c
        return d

    def regler_es(self, episodes, couts=None, penalite_cout=0.0, generations=40, graine=0):
        """episodes : liste de (x creux, scores). Note = réussite attendue de l'exécutant choisi
        (argmax, comme au déploiement) moins la pénalité de coût. Retourne (note avant, note après)."""
        if self.svd is None:
            self.decomposer()
        couts = couts or [0.0] * self.L
        r = len(self.svd[1])

        def appliquer(theta):
            self.echelles = [math.exp(t) for t in theta[:r]]
            self.biais_es = list(theta[r:])

        U, sig, V = self.svd
        # Vᵀx ne dépend pas des paramètres réglés : calculé une fois par épisode.
        proj = [[sum(V[k][i] * v for i, v in x.items()) for k in range(r)] for x, _ in episodes]

        def note(theta):
            ech = [math.exp(t) for t in theta[:r]]
            bias = [self.b[l] + theta[r + l] for l in range(self.L)]
            tot = 0.0
            for (x, scores), p in zip(episodes, proj):
                s = [sig[k] * ech[k] * p[k] for k in range(r)]
                lg = [sum(U[l][k] * s[k] for k in range(r)) + bias[l] for l in range(self.L)]
                k = max(range(self.L), key=lambda l: lg[l])
                tot += scores[k] - penalite_cout * couts[k]
            return tot / max(1, len(episodes))

        theta0 = [0.0] * (r + self.L)
        avant = note(theta0)
        best, apres, _ = sepcma.optimiser(note, theta0, sigma0=0.3, generations=generations, graine=graine)
        if apres >= avant:
            appliquer(best)
        else:
            appliquer(theta0)
            apres = avant
        return avant, apres

    # --- sauvegarde en format ouvert ---------------------------------------------------------
    def vers_json(self):
        d = {"schema": "aspace.v6.neo-r04.tete.v1", "executants": self.executants, "dim": self.dim,
             "b": self.b, "biais_es": self.biais_es}
        if self.svd is None:
            d["W"] = [{str(i): v for i, v in enumerate(row) if v != 0.0} for row in self.W]
        else:
            U, sig, V = self.svd
            d["svd"] = {"U": U, "sigma": sig, "echelles": self.echelles,
                        "V": [{str(i): v for i, v in enumerate(row) if v != 0.0} for row in V]}
        return d

    @classmethod
    def depuis_json(cls, d):
        t = cls(d["executants"], d["dim"])
        t.b, t.biais_es = d["b"], d.get("biais_es", [0.0] * t.L)
        if "svd" in d:
            s = d["svd"]
            V = [[0.0] * t.dim for _ in s["V"]]
            for k, row in enumerate(s["V"]):
                for i, v in row.items():
                    V[k][int(i)] = v
            t.svd, t.echelles = (s["U"], s["sigma"], V), s["echelles"]
        else:
            t.W = [[0.0] * t.dim for _ in d["W"]]
            for l, row in enumerate(d["W"]):
                for i, v in row.items():
                    t.W[l][int(i)] = v
        return t

    def sauver(self, chemin):
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(self.vers_json(), f, ensure_ascii=False)

    @classmethod
    def charger(cls, chemin):
        with open(chemin, encoding="utf-8") as f:
            return cls.depuis_json(json.load(f))
