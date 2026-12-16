"""AMADEUS Nano : le chef d'orchestre souverain, avec ses propres poids.

Architecture (spécification AMADEUS, AMD-S01, et les derniers travaux publiés) :

- Colonne vertébrale : blocs d'espace d'états sélectif dans l'esprit de Mamba-3 (Lahoti, Li, Chen,
  Wang, Bick, Kolter, Dao, Gu, mars 2026). Récurrence exponentielle-trapézoïdale
  h_t = α_t·R(θ_t)·h_{t-1} + β_t·R(θ_t)·v_{t-1} + γ_t·v_t, avec α_t = exp(Δ_t A), β_t = (1-λ_t) Δ_t α_t,
  γ_t = λ_t Δ_t et λ_t appris ; état complexe (rotation R(θ_t) dépendante des données, équivalente à un
  RoPE dépendant des données) ; B et C normalisés avec biais ; pas de convolution courte ; sortie
  portée par une porte silu. Variante SISO ; la forme MIMO reste à faire.
- Profondeur adaptative (MoD de la spec) : sorties intermédiaires après certains blocs, chacune
  supervisée ; à l'usage, le chef s'arrête à la première sortie assez sûre d'elle.
- Têtes typées (pas de texte généré) : exécutant (une valeur par exécutant du pool, comme la tête de
  sélection de Fugu), forme du flux (seul, producteur-vérificateur, meilleur-de-N, comme le Conductor
  de Fugu Ultra), valeur attendue.
- Voie large : la mémoire lexicale et l'état de mission (mêmes traits que NEO-R04), droit vers les
  têtes, à côté de la voie profonde du SSM (« large et profond ») ; à l'entraînement, la voie profonde
  est coupée au hasard pour qu'elle n'apprenne que ce qu'elle ajoute.
- Prédicteur latent JEPA, utilisé à l'entraînement (voir jepa.py).

Tout tourne sur le processeur avec numpy : la config champion 4×128 tient en quelques mégaoctets.
"""
import numpy as np

from . import autograd as ag
from .jetons import DIM_TRAITS, VOCAB

# Les traits creux reçoivent peu de pas chacun : la voie large apprend avec un pas effectif plus grand.
ECHELLE_LARGE = 20.0
FORMES = ("seul", "producteur_verificateur", "meilleur_de_n")
CONFIGS = {
    "micro-2x32": {"blocs": 2, "d": 32, "etat": 8, "sorties": (1, 2)},
    "nano-4x128": {"blocs": 4, "d": 128, "etat": 16, "sorties": (2, 4)},
    "nano-8x256": {"blocs": 8, "d": 256, "etat": 16, "sorties": (2, 4, 8)},
}


def _init(rnd, *forme, echelle=None):
    echelle = echelle if echelle is not None else 1.0 / np.sqrt(forme[0])
    return rnd.standard_normal(forme) * echelle


class ChefNano:
    def __init__(self, executants, config="nano-4x128", graine=0, poids=None):
        self.executants = list(executants)
        self.nom_config = config
        c = CONFIGS[config]
        self.L, self.d, self.N = c["blocs"], c["d"], c["etat"]
        self.sorties = tuple(c["sorties"])
        self.K = len(self.executants)
        self.R = max(4, self.d // 16)
        self.p = {}
        self.abandon, self._rnd, self.training_large = 0.0, np.random.default_rng(graine + 1), True
        if poids is not None:
            self.p = {k: ag.param(np.asarray(v, dtype=ag.DTYPE)) for k, v in poids.items()}
            return
        rnd = np.random.default_rng(graine)
        d, N, R, h = self.d, self.N, self.R, self.N // 2
        self.p["emb"] = ag.param(rnd.standard_normal((VOCAB, d)) * 0.5)
        for i in range(self.L):
            q = "b%d." % i
            self.p[q + "norme"] = ag.param(np.ones(d))
            self.p[q + "W_in"] = ag.param(_init(rnd, d, 2 * d))
            self.p[q + "W_dt1"] = ag.param(_init(rnd, d, R))
            self.p[q + "W_dt2"] = ag.param(_init(rnd, R, d))
            dt = np.exp(rnd.uniform(np.log(1e-3), np.log(1e-1), d))
            self.p[q + "b_dt"] = ag.param(np.log(np.expm1(dt)))
            self.p[q + "W_lam"] = ag.param(_init(rnd, d, 1))
            self.p[q + "b_lam"] = ag.param(np.zeros(1))
            self.p[q + "W_B"] = ag.param(_init(rnd, d, N))
            self.p[q + "W_C"] = ag.param(_init(rnd, d, N))
            self.p[q + "g_B"] = ag.param(np.ones(N))
            self.p[q + "g_C"] = ag.param(np.ones(N))
            self.p[q + "b_B"] = ag.param(np.zeros(N))
            self.p[q + "b_C"] = ag.param(np.zeros(N))
            self.p[q + "W_th"] = ag.param(_init(rnd, d, h, echelle=0.1 / np.sqrt(d)))
            self.p[q + "A_log"] = ag.param(np.log(np.tile(np.arange(1, h + 1, dtype=float), (d, 1))))
            self.p[q + "D"] = ag.param(np.ones(d))
            self.p[q + "W_out"] = ag.param(_init(rnd, d, d, echelle=0.5 / np.sqrt(d)))
        nt = self.K + len(FORMES) + 1
        for s in self.sorties:
            self.p["s%d.norme" % s] = ag.param(np.ones(d))
            self.p["s%d.W" % s] = ag.param(_init(rnd, d, nt, echelle=0.1 / np.sqrt(d)))
            self.p["s%d.b" % s] = ag.param(np.zeros(nt))
        # Voie large : des traits (mots, paires, trigrammes, état de mission) droit vers les têtes,
        # comme la tête de sélection de Fugu sur un état caché. Un trait jamais vu pèse presque zéro.
        self.p["large.W"] = ag.param(_init(rnd, DIM_TRAITS, nt, echelle=0.01 / ECHELLE_LARGE))
        self.p["jepa.W1"] = ag.param(_init(rnd, d, d))
        self.p["jepa.b1"] = ag.param(np.zeros(d))
        self.p["jepa.W2"] = ag.param(_init(rnd, d, d))

    # --- comptes ---
    def nb_parametres(self, sans_embedding=False):
        return int(sum(v.v.size for k, v in self.p.items() if not (sans_embedding and k == "emb")))

    def parametres(self, prefixe=None):
        return [v for k, v in self.p.items() if prefixe is None or k.startswith(prefixe)]

    # --- calcul ---
    def bloc(self, i, x, longueur):
        """x : (B, T, d). Projections calculées d'un coup, puis la récurrence pas à pas."""
        P = lambda n: self.p["b%d.%s" % (i, n)]  # noqa: E731
        hN = self.N // 2
        xn = ag.rmsnorm(x, P("norme"))
        uz = xn @ P("W_in")
        u = uz[:, :, :self.d].silu()
        z = uz[:, :, self.d:]
        dt = (u @ P("W_dt1") @ P("W_dt2") + P("b_dt")).softplus()          # (B,T,d)
        lam = (u @ P("W_lam") + P("b_lam")).sigmoid()                       # (B,T,1)
        Bm = ag.rmsnorm(u @ P("W_B"), P("g_B")) + P("b_B")                  # (B,T,N)
        Cm = ag.rmsnorm(u @ P("W_C"), P("g_C")) + P("b_C")
        th = u @ P("W_th")                                                  # (B,T,N/2)
        A = -(P("A_log").exp())                                             # (d,N/2)
        B_, T_ = x.shape[0], longueur
        hr = hi = None
        vr_prec = vi_prec = None
        ys = []
        for t in range(T_):
            dt_t = dt[:, t, :].reshape(B_, self.d, 1)
            a_t = (dt_t * A).exp()                                          # (B,d,N/2)
            l_t = lam[:, t, :].reshape(B_, 1, 1)
            u_t = u[:, t, :].reshape(B_, self.d, 1)
            b_t = Bm[:, t, :]
            vr = u_t * b_t[:, :hN].reshape(B_, 1, hN)
            vi = u_t * b_t[:, hN:].reshape(B_, 1, hN)
            g_t = l_t * dt_t
            if hr is None:
                hr, hi = g_t * vr, g_t * vi
            else:
                ang = th[:, t, :].reshape(B_, 1, hN)
                c, s = ang.cos(), ang.sin()
                rr, ri = c * hr - s * hi, s * hr + c * hi
                pr, pi = c * vr_prec - s * vi_prec, s * vr_prec + c * vi_prec
                beta = (1 - l_t) * dt_t * a_t
                hr = a_t * rr + beta * pr + g_t * vr
                hi = a_t * ri + beta * pi + g_t * vi
            vr_prec, vi_prec = vr, vi
            c_t = Cm[:, t, :]
            y = (hr * c_t[:, :hN].reshape(B_, 1, hN)).sum(axis=2) + (hi * c_t[:, hN:].reshape(B_, 1, hN)).sum(axis=2)
            ys.append(y + P("D") * u[:, t, :])
        y = ag.stack(ys, axis=1)                                            # (B,T,d)
        return x + (y * z[:, :T_, :].silu()) @ P("W_out")

    def progressif(self, ids, longueurs, traits=None):
        """Lit la demande bloc après bloc et rend (sortie, représentation au dernier jeton réel)
        à chaque sortie : la profondeur adaptative s'arrête quand elle veut, sans recalcul."""
        ids = np.asarray(ids)
        T_ = ids.shape[1]
        emb = self.p["emb"]
        x = ag.T(emb.v[ids], (emb,), None)

        def regle(g, ids=ids):
            z = np.zeros_like(emb.v)
            np.add.at(z, ids, g)
            return (z,)
        x.regle = regle
        lec = (np.arange(len(longueurs)), np.asarray(longueurs) - 1)
        lex = self.voie_large(traits)
        for i in range(self.L):
            x = self.bloc(i, x, T_)
            s = i + 1
            if s in self.sorties:
                r = ag.rmsnorm(x, self.p["s%d.norme" % s])[lec]
                if self.abandon and lex is not None and self.training_large:
                    # À l'entraînement, la voie profonde est coupée au hasard pour une partie du lot :
                    # la voie large doit savoir router seule, et la profonde n'apprend que ce qu'elle ajoute.
                    garde = (self._rnd.random((r.v.shape[0], 1)) >= self.abandon).astype(ag.DTYPE)
                    r = r * ag.T(garde, requiert=False)
                r.large = lex
                yield s, r

    def encoder(self, ids, longueurs, traits=None):
        """{sortie: représentation (B, d)} pour toutes les sorties."""
        return dict(self.progressif(ids, longueurs, traits))

    def voie_large(self, traits):
        if traits is None or "large.W" not in self.p:
            return None
        return (ag.T(np.asarray(traits, dtype=ag.DTYPE), requiert=False) @ self.p["large.W"]) * ECHELLE_LARGE

    def tetes(self, rep, s):
        o = rep @ self.p["s%d.W" % s] + self.p["s%d.b" % s]
        if getattr(rep, "large", None) is not None:
            o = o + rep.large
        K, F = self.K, len(FORMES)
        return {"executant": o[:, :K], "forme": o[:, K:K + F], "valeur": o[:, K + F:K + F + 1]}

    def predire_latent(self, rep):
        return (rep @ self.p["jepa.W1"] + self.p["jepa.b1"]).silu() @ self.p["jepa.W2"]

    def etat_poids(self):
        return {k: v.v for k, v in self.p.items()}
