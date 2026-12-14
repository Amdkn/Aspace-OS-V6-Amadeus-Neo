"""Brief STAP « BlenderWorld » (ADR 0031, chaîne 2, P10 : raffinement par la preuve).

Concept relevé dans BlenderWorld (MIT, révision dd4f357) et réécrit, rien n'est copié :
- un juge note une pièce sur des critères binaires pondérés et sur des dimensions de 1 à 10 ;
  le score final est la moyenne des deux, sur 100 ; une notation incomplète est une erreur,
  jamais un zéro silencieux ;
- une mesure objective compare le rendu à sa référence, pixel par pixel ;
- une révision n'est gardée que si la mesure s'améliore.
Bibliothèque standard seulement : les images sont lues en PPM binaire (P6), le format le plus simple
qu'un rendu Blender peut écrire sans dépendance.
"""


class ScoreError(ValueError):
    pass


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    parts, i = [], 0
    while len(parts) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            while data[i:i + 1] not in (b"\n", b""):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        parts.append(data[i:j])
        i = j
    if parts[0] != b"P6" or int(parts[3]) != 255:
        raise ScoreError("seul le PPM binaire 8 bits (P6) est lu")
    w, h = int(parts[1]), int(parts[2])
    pixels = data[i + 1:i + 1 + w * h * 3]
    if len(pixels) != w * h * 3:
        raise ScoreError("image tronquée")
    return w, h, pixels


def pixel_similarity(render, reference):
    """1.0 pour des images identiques, 0.0 pour l'écart maximal. Tailles différentes : erreur."""
    w1, h1, a = read_ppm(render)
    w2, h2, b = read_ppm(reference)
    if (w1, h1) != (w2, h2):
        raise ScoreError("le rendu et la référence n'ont pas la même taille")
    diff = sum(abs(x - y) for x, y in zip(a, b))
    return round(1.0 - diff / (255 * len(a)), 6)


def fused_score(rubrics, rubric_scores, dimension_scores):
    """rubrics : [{id, weight}] ; rubric_scores : [{id, score 0|1}] ; dimension_scores : [{id, score 1..10}]."""
    ids = [r["id"] for r in rubrics]
    got = [r["id"] for r in rubric_scores]
    if sorted(got) != sorted(ids) or len(set(got)) != len(got):
        raise ScoreError("critères manquants ou en double")
    if any(type(r.get("score")) is not int or r["score"] not in (0, 1) for r in rubric_scores):
        raise ScoreError("un critère se note 0 ou 1")
    if not dimension_scores or len({d["id"] for d in dimension_scores}) != len(dimension_scores):
        raise ScoreError("dimensions manquantes ou en double")
    if any(type(d.get("score")) is not int or not 1 <= d["score"] <= 10 for d in dimension_scores):
        raise ScoreError("une dimension se note de 1 à 10")
    weights = {r["id"]: r["weight"] for r in rubrics}
    total = sum(weights.values())
    if total <= 0:
        raise ScoreError("poids nuls")
    rubric = 100 * sum(weights[r["id"]] * r["score"] for r in rubric_scores) / total
    dimension = 10 * sum(d["score"] for d in dimension_scores) / len(dimension_scores)
    return round(0.5 * (rubric + dimension), 6)


def accept_revision(previous, candidate):
    """P10 : on ne garde que ce qu'une mesure montre meilleur. Égalité : on garde l'existant."""
    if candidate is None:
        return False
    if previous is None:
        return True
    return candidate > previous
