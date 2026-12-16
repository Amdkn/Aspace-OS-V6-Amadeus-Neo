"""sep-CMA-ES (Ros et Hansen, 2008) : CMA-ES à covariance diagonale.

C'est la stratégie évolutionnaire que Trinity et Fugu utilisent pour le réglage de bout en bout : elle
n'a besoin que d'une note par candidat (réussi ou raté), pas d'un gradient. Ici on MAXIMISE la note.
"""
import math
import random


def optimiser(note, x0, sigma0=0.3, generations=60, graine=0, lam=None):
    n = len(x0)
    rnd = random.Random(graine)
    lam = lam or 4 + int(3 * math.log(n))
    mu = lam // 2
    w = [math.log(mu + 0.5) - math.log(i + 1) for i in range(mu)]
    s = sum(w)
    w = [v / s for v in w]
    mueff = 1.0 / sum(v * v for v in w)
    cs = (mueff + 2) / (n + mueff + 5)
    ds = 1 + 2 * max(0.0, math.sqrt((mueff - 1) / (n + 1)) - 1) + cs
    cc = (4 + mueff / n) / (n + 4 + 2 * mueff / n)
    c1 = 2 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1 - c1, 2 * (mueff - 2 + 1 / mueff) / ((n + 2) ** 2 + mueff))
    # covariance diagonale : apprentissage accéléré de (n + 2) / 3 (Ros et Hansen)
    c1, cmu = min(1.0, c1 * (n + 2) / 3), min(1.0, cmu * (n + 2) / 3)
    if c1 + cmu > 1:
        f = 1.0 / (c1 + cmu)
        c1, cmu = c1 * f, cmu * f
    chin = math.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
    m, sigma = list(x0), sigma0
    D = [1.0] * n
    ps, pc = [0.0] * n, [0.0] * n
    meilleur, note_meilleure = list(x0), note(x0)
    historique = [note_meilleure]
    for g in range(generations):
        pop = []
        for _ in range(lam):
            z = [rnd.gauss(0, 1) for _ in range(n)]
            x = [m[i] + sigma * D[i] * z[i] for i in range(n)]
            pop.append((note(x), z, x))
        pop.sort(key=lambda t: -t[0])
        if pop[0][0] > note_meilleure:
            note_meilleure, meilleur = pop[0][0], list(pop[0][2])
        historique.append(note_meilleure)
        zw = [sum(w[k] * pop[k][1][i] for k in range(mu)) for i in range(n)]
        m = [m[i] + sigma * D[i] * zw[i] for i in range(n)]
        ps = [(1 - cs) * ps[i] + math.sqrt(cs * (2 - cs) * mueff) * zw[i] for i in range(n)]
        nps = math.sqrt(sum(v * v for v in ps))
        hs = 1.0 if nps / math.sqrt(1 - (1 - cs) ** (2 * (g + 1))) < (1.4 + 2 / (n + 1)) * chin else 0.0
        pc = [(1 - cc) * pc[i] + hs * math.sqrt(cc * (2 - cc) * mueff) * D[i] * zw[i] for i in range(n)]
        C = [D[i] * D[i] for i in range(n)]
        for i in range(n):
            rmu = sum(w[k] * (D[i] * pop[k][1][i]) ** 2 for k in range(mu))
            C[i] = (1 - c1 - cmu) * C[i] + c1 * (pc[i] ** 2 + (1 - hs) * cc * (2 - cc) * C[i]) + cmu * rmu
        D = [math.sqrt(max(c, 1e-20)) for c in C]
        sigma *= math.exp((cs / ds) * (nps / chin - 1))
        sigma = min(max(sigma, 1e-8), 1e3)
    return meilleur, note_meilleure, historique
