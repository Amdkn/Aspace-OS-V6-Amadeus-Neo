"""Les exécutants : modèles locaux (Ollama), outils déterministes, et modèles distants compatibles
OpenAI seulement quand pool.json les active. Aucune clé n'est écrite dans le dépôt : un exécutant
distant lit sa clé dans la variable d'environnement que pool.json nomme, et devient « indisponible »
si elle manque.

Chaque appel rend un statut mesuré : ok, delai, indisponible, refus, erreur, avec sa durée.
"""
import ast
import json
import operator
import os
import re
import time
import urllib.error
import urllib.request

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(n):
    if isinstance(n, ast.Expression):
        return _eval(n.body)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        if isinstance(n.op, ast.Pow) and abs(_eval(n.right)) > 64:
            raise ValueError("exposant trop grand")
        return _OPS[type(n.op)](_eval(n.left), _eval(n.right))
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_eval(n.operand))
    raise ValueError("expression non arithmétique")


def outil_calcul(texte):
    """Calcul exact, sans modèle : un autre paradigme que le LLM, que la tête peut choisir."""
    expr = max(re.findall(r"[\d\s.,()+\-*/%^]+", texte or ""), key=len, default="").replace(",", ".").replace("^", "**").strip()
    if not re.search(r"\d", expr):
        raise ValueError("aucune expression")
    return str(_eval(ast.parse(expr, mode="eval")))


OUTILS = {"calcul": outil_calcul}


def _post(url, corps, entetes, delai):
    req = urllib.request.Request(url, data=json.dumps(corps).encode("utf-8"),
                                 headers=dict({"Content-Type": "application/json"}, **entetes))
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read())


def executer(executant, consigne, delai=120):
    m = executant["moteur"]
    t0 = time.monotonic()

    def fin(statut, sortie="", detail=""):
        return {"statut": statut, "sortie": sortie, "detail": detail, "duree_s": round(time.monotonic() - t0, 3)}

    try:
        if m["type"] == "outil":
            return fin("ok", OUTILS[m["nom"]](consigne))
        if m["type"] == "ollama":
            hote = m.get("hote") or os.environ.get("OLLAMA_HOST") or "http://localhost:11434"
            r = _post(hote.rstrip("/") + "/api/generate", {"model": m["modele"], "prompt": consigne, "stream": False}, {}, delai)
            return fin("ok", r.get("response", ""))
        if m["type"] == "openai_compatible":
            cle = os.environ.get(m.get("cle_env", ""), "")
            if not cle:
                return fin("indisponible", detail="variable %s absente" % m.get("cle_env"))
            r = _post(m["url"].rstrip("/") + "/chat/completions",
                      {"model": m["modele"], "messages": [{"role": "user", "content": consigne}]},
                      {"Authorization": "Bearer " + cle}, delai)
            ch = r["choices"][0]
            if ch.get("finish_reason") == "content_filter":
                return fin("refus", detail="finish_reason content_filter")
            return fin("ok", ch["message"]["content"] or "")
        return fin("erreur", detail="moteur inconnu")
    except ValueError as e:
        return fin("erreur", detail=str(e))
    except TimeoutError:
        return fin("delai", detail="délai de %ss dépassé" % delai)
    except urllib.error.HTTPError as e:
        return fin("refus" if e.code in (400, 403) and "safety" in str(e.read()[:400]).lower() else "indisponible",
                   detail="HTTP %d" % e.code)
    except (urllib.error.URLError, ConnectionError, OSError) as e:
        if "timed out" in str(e):
            return fin("delai", detail="délai de %ss dépassé" % delai)
        return fin("indisponible", detail=str(e)[:200])
