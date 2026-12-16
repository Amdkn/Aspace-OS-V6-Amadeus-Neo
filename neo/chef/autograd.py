"""Différentiation automatique minimale sur numpy (mode inverse, sur bande).

Le chef d'orchestre a ses propres poids et les apprend lui-même : pas de PyTorch, pas de service
distant, seulement numpy sur le processeur d'Amadeus. Chaque opération garde ses parents et sa règle
de dérivation ; `retropropager` parcourt le graphe à l'envers. Les tests comparent chaque règle à une
dérivée numérique.
"""
import numpy as np

DTYPE = np.float64


def _reduire(g, forme):
    """Ramène un gradient diffusé (broadcast) à la forme de l'opérande."""
    while g.ndim > len(forme):
        g = g.sum(axis=0)
    for i, n in enumerate(forme):
        if n == 1 and g.shape[i] != 1:
            g = g.sum(axis=i, keepdims=True)
    return g


class T:
    __slots__ = ("v", "g", "parents", "regle", "requiert", "large")

    def __init__(self, v, parents=(), regle=None, requiert=None):
        self.v = np.asarray(v, dtype=DTYPE)
        self.g = None
        self.parents = parents
        self.regle = regle
        self.requiert = any(p.requiert for p in parents) if requiert is None else requiert
        self.large = None  # logits de la voie large attachés à une représentation (modele.py)

    shape = property(lambda s: s.v.shape)

    def __repr__(self):
        return "T(%s)" % (self.v.shape,)

    # --- arithmétique ---
    def __add__(self, o):
        o = _t(o)
        return T(self.v + o.v, (self, o), lambda g: (_reduire(g, self.v.shape), _reduire(g, o.v.shape)))

    __radd__ = __add__

    def __sub__(self, o):
        o = _t(o)
        return T(self.v - o.v, (self, o), lambda g: (_reduire(g, self.v.shape), _reduire(-g, o.v.shape)))

    def __rsub__(self, o):
        return _t(o) - self

    def __mul__(self, o):
        o = _t(o)
        return T(self.v * o.v, (self, o),
                 lambda g: (_reduire(g * o.v, self.v.shape), _reduire(g * self.v, o.v.shape)))

    __rmul__ = __mul__

    def __neg__(self):
        return T(-self.v, (self,), lambda g: (-g,))

    def __truediv__(self, o):
        o = _t(o)
        return self * o ** -1.0

    def __pow__(self, k):
        return T(self.v ** k, (self,), lambda g: (g * k * self.v ** (k - 1),))

    def __matmul__(self, o):
        def regle(g):
            ga = g @ np.swapaxes(o.v, -1, -2)
            gb = np.swapaxes(self.v, -1, -2) @ g
            return _reduire(ga, self.v.shape), _reduire(gb, o.v.shape)
        return T(self.v @ o.v, (self, o), regle)

    def __getitem__(self, idx):
        def regle(g):
            z = np.zeros_like(self.v)
            np.add.at(z, idx, g)
            return (z,)
        return T(self.v[idx], (self,), regle)

    # --- formes ---
    def reshape(self, *forme):
        return T(self.v.reshape(*forme), (self,), lambda g: (g.reshape(self.v.shape),))

    def transpose(self, *axes):
        inv = np.argsort(axes)
        return T(self.v.transpose(*axes), (self,), lambda g: (g.transpose(*inv),))

    def sum(self, axis=None, keepdims=False):
        def regle(g):
            if axis is not None and not keepdims:
                g = np.expand_dims(g, axis)
            return (np.broadcast_to(g, self.v.shape).copy(),)
        return T(self.v.sum(axis=axis, keepdims=keepdims), (self,), regle)

    def mean(self, axis=None, keepdims=False):
        n = self.v.size if axis is None else self.v.shape[axis]
        return self.sum(axis, keepdims) * (1.0 / n)

    # --- fonctions ---
    def exp(self):
        e = np.exp(self.v)
        return T(e, (self,), lambda g: (g * e,))

    def log(self):
        return T(np.log(self.v), (self,), lambda g: (g / self.v,))

    def tanh(self):
        t = np.tanh(self.v)
        return T(t, (self,), lambda g: (g * (1 - t * t),))

    def sigmoid(self):
        s = 1.0 / (1.0 + np.exp(-self.v))
        return T(s, (self,), lambda g: (g * s * (1 - s),))

    def softplus(self):
        s = 1.0 / (1.0 + np.exp(-self.v))
        return T(np.logaddexp(0.0, self.v), (self,), lambda g: (g * s,))

    def silu(self):
        s = 1.0 / (1.0 + np.exp(-self.v))
        return T(self.v * s, (self,), lambda g: (g * (s + self.v * s * (1 - s)),))

    def cos(self):
        return T(np.cos(self.v), (self,), lambda g: (-g * np.sin(self.v),))

    def sin(self):
        return T(np.sin(self.v), (self,), lambda g: (g * np.cos(self.v),))

    def log_softmax(self, axis=-1):
        m = self.v.max(axis=axis, keepdims=True)
        z = self.v - m
        lse = np.log(np.exp(z).sum(axis=axis, keepdims=True))
        out = z - lse
        p = np.exp(out)
        return T(out, (self,), lambda g: (g - p * g.sum(axis=axis, keepdims=True),))

    # --- rétropropagation ---
    def retropropager(self, g=None):
        ordre, vus = [], set()

        def visiter(n):
            pile = [(n, False)]
            while pile:
                x, fait = pile.pop()
                if fait:
                    ordre.append(x)
                    continue
                if id(x) in vus or not x.requiert:
                    continue
                vus.add(id(x))
                pile.append((x, True))
                for p in x.parents:
                    pile.append((p, False))
        visiter(self)
        self.g = np.ones_like(self.v) if g is None else g
        for x in reversed(ordre):
            if x.regle is None or x.g is None:
                continue
            for p, gp in zip(x.parents, x.regle(x.g)):
                if p.requiert:
                    p.g = gp if p.g is None else p.g + gp
            if x.parents:
                x.g = None  # libère la mémoire des nœuds intermédiaires


def _t(x):
    return x if isinstance(x, T) else T(x, requiert=False)


def param(v):
    return T(v, requiert=True)


def concat(xs, axis=-1):
    tailles = [x.v.shape[axis] for x in xs]
    bornes = np.cumsum([0] + tailles)

    def regle(g):
        return tuple(np.take(g, range(bornes[i], bornes[i + 1]), axis=axis) for i in range(len(xs)))
    return T(np.concatenate([x.v for x in xs], axis=axis), tuple(xs), regle)


def stack(xs, axis=1):
    def regle(g):
        return tuple(np.take(g, i, axis=axis) for i in range(len(xs)))
    return T(np.stack([x.v for x in xs], axis=axis), tuple(xs), regle)


def rmsnorm(x, gain, eps=1e-6):
    ms = (x * x).mean(axis=-1, keepdims=True)
    return x * (ms + eps) ** -0.5 * gain


class Adam:
    def __init__(self, params, lr=3e-3, b1=0.9, b2=0.999, eps=1e-8, decroissance=0.0, borne=1.0):
        self.p = list(params)
        self.lr, self.b1, self.b2, self.eps, self.wd, self.borne = lr, b1, b2, eps, decroissance, borne
        self.m = [np.zeros_like(p.v) for p in self.p]
        self.s = [np.zeros_like(p.v) for p in self.p]
        self.t = 0

    def pas(self):
        self.t += 1
        gs = [p.g if p.g is not None else np.zeros_like(p.v) for p in self.p]
        norme = np.sqrt(sum(float((g * g).sum()) for g in gs))
        k = min(1.0, self.borne / (norme + 1e-12)) if self.borne else 1.0
        for i, (p, g) in enumerate(zip(self.p, gs)):
            g = g * k
            self.m[i] = self.b1 * self.m[i] + (1 - self.b1) * g
            self.s[i] = self.b2 * self.s[i] + (1 - self.b2) * g * g
            mh = self.m[i] / (1 - self.b1 ** self.t)
            sh = self.s[i] / (1 - self.b2 ** self.t)
            p.v -= self.lr * (mh / (np.sqrt(sh) + self.eps) + self.wd * p.v)
            p.g = None
        return norme
