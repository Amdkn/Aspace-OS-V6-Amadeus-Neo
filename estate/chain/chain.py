#!/usr/bin/env python3
"""W05-M03 : chaîne de traitement d'un lot, sans retraitement quand un modèle change.

Chaque étape a un nom, un modèle et une version. Sa sortie pour un élément est rangée sous la clé
sha256(étape, modèle, version, empreinte de l'entrée). Changer le modèle d'une étape ne refait que cette
étape et celles qui en dépendent ; les étapes amont sont relues depuis le cache.
Le débit de chaque étape (éléments traités, relus, secondes, éléments par seconde) est ajouté au journal.

Usage : chain.py --batch DOSSIER --cache DOSSIER --log FICHIER.jsonl --config chaine.json
Le lot est un dossier de fichiers texte ; un fichier peut contenir plusieurs éléments séparés par une ligne
qui commence par "## " (cas des exports Gemini), sinon le fichier entier est un élément.
"""
import argparse, collections, hashlib, json, pathlib, re, sys, time

WORD = re.compile(r"[a-zà-ÿ]{5,}")
STOP = set("""avoir cette comme entre encore alors aussi autre avant après depuis leurs notre votre
quand sans sous toute toutes tous très faire peut plus moins dans pour avec elle elles nous vous
about which their there would could should these those other being where while after before""".split())


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


# Modèles locaux et déterministes. Un vrai modèle (GLiNER, un LLM) se branche ici sous un autre nom.
def segment_v1(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return {"lines": len(lines), "chars": sum(map(len, lines)), "text": "\n".join(lines)}


def keywords_v1(seg):
    counts = collections.Counter(w for w in WORD.findall(seg["text"].lower()) if w not in STOP)
    return {"keywords": [w for w, _ in counts.most_common(10)]}


def keywords_v2(seg):
    words = [w for w in WORD.findall(seg["text"].lower()) if w not in STOP]
    counts = collections.Counter(words) + collections.Counter(" ".join(p) for p in zip(words, words[1:]))
    return {"keywords": [w for w, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]}


def tags_v1(kw):
    return {"tags": sorted({k.split()[0][:12] for k in kw["keywords"]})}


MODELS = {("segment", "local-segment", "1"): segment_v1,
          ("keywords", "local-keywords", "1"): keywords_v1,
          ("keywords", "local-keywords", "2"): keywords_v2,
          ("tags", "local-tags", "1"): tags_v1}


def items_of(batch: pathlib.Path):
    for f in sorted(p for p in batch.rglob("*") if p.is_file()):
        text = f.read_text(encoding="utf-8", errors="replace")
        parts = re.split(r"(?m)^(?=## )", text)
        parts = [p for p in parts if p.strip()]
        for i, part in enumerate(parts if len(parts) > 1 else [text]):
            yield f"{f.relative_to(batch).as_posix()}#{i}", part


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--batch", required=True, type=pathlib.Path)
    a.add_argument("--cache", required=True, type=pathlib.Path)
    a.add_argument("--log", required=True, type=pathlib.Path)
    a.add_argument("--config", required=True, type=pathlib.Path)
    args = a.parse_args()
    stages = json.loads(args.config.read_text())["stages"]
    args.cache.mkdir(parents=True, exist_ok=True)
    current = {key: {"text": text} for key, text in items_of(args.batch)}
    current_digest = {key: digest(v) for key, v in current.items()}
    run = {"batch_items": len(current), "config": digest(stages), "stages": []}
    for stage in stages:
        fn = MODELS[(stage["name"], stage["model"], stage["version"])]
        processed = reused = 0
        started = time.monotonic()
        out, out_digest = {}, {}
        for key, value in current.items():
            cache_key = digest([stage["name"], stage["model"], stage["version"], current_digest[key]])
            path = args.cache / cache_key[:2] / f"{cache_key}.json"
            if path.exists():
                result = json.loads(path.read_text())
                reused += 1
            else:
                result = fn(value if stage["name"] != "segment" else value["text"])
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True))
                processed += 1
            out[key] = result
            out_digest[key] = digest(result)
        seconds = time.monotonic() - started
        run["stages"].append({"stage": stage["name"], "model": stage["model"], "version": stage["version"],
                              "processed": processed, "reused": reused, "seconds": round(seconds, 4),
                              "items_per_second": round(len(current) / seconds, 1) if seconds else None})
        current, current_digest = out, out_digest
    run["output_sha256"] = digest(sorted(current_digest.items()))
    run["logged_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with args.log.open("a") as log:
        log.write(json.dumps(run) + "\n")
    print(json.dumps(run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
