#!/usr/bin/env python3
"""W06-M02 : épreuve GigaToken (marcelroed/gigatoken, MIT, ENCAPSULATE) pour estate/stap/trial.py.

Compare jeton par jeton GigaToken et le tokeniseur Hugging Face (`tokenizers`) chargés depuis le même
tokenizer.json, sur un lot lu dans un dépôt git à une révision figée (git show REV:chemin, jamais l'arbre de
travail). Écrit dans $OUT uniquement ce qui est déterministe : le manifeste du lot, l'empreinte des jetons de
chaque document et le verdict de parité. Le débit, qui varie d'un passage à l'autre, va sur stderr et, si
--metrics est donné, en une ligne JSON ajoutée à ce fichier hors de $OUT.
Code de sortie 3 si un seul jeton diffère ou si un décodage ne redonne pas le texte.

Usage (via trial.py) :
  trial.py --asset ID --from 0 --to 2 --revision SHA_AMONT --batch REF --evidence-url https://... -- \
    python3 estate/stap/trial_gigatoken.py --repo DEPOT --rev SHA_LOT --tokenizer tokenizer.json \
      [--repeat 200] [--metrics metrics.jsonl] chemin.md ...
"""
import argparse, hashlib, importlib.metadata, json, os, pathlib, subprocess, sys, time

import gigatoken as gt
import numpy as np
import tokenizers


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ids_digest(ids) -> str:
    return sha(np.asarray(ids, dtype="<u4").tobytes())


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--repo", required=True)
    a.add_argument("--rev", required=True)
    a.add_argument("--tokenizer", required=True)
    a.add_argument("--repeat", type=int, default=200, help="copies du lot pour la mesure de débit")
    a.add_argument("--metrics")
    a.add_argument("paths", nargs="+")
    args = a.parse_args()
    out = pathlib.Path(os.environ["OUT"])

    docs = [subprocess.run(["git", "-C", args.repo, "show", f"{args.rev}:{p}"], check=True, capture_output=True).stdout
            for p in args.paths]
    tok_json = pathlib.Path(args.tokenizer).read_bytes()
    giga = gt.Tokenizer(args.tokenizer)
    ref = tokenizers.Tokenizer.from_file(args.tokenizer)
    texts = [d.decode("utf-8") for d in docs]

    g_ids = giga.encode_batch_list(texts)
    r_ids = [e.ids for e in ref.encode_batch(texts)]
    rows, mismatches = [], []
    for p, d, g, r in zip(args.paths, docs, g_ids, r_ids):
        g, r = list(map(int, g)), list(r)
        roundtrip = giga.decode(g) == d
        if g != r or not roundtrip:
            first = next((i for i, (x, y) in enumerate(zip(g, r)) if x != y), min(len(g), len(r)))
            mismatches.append({"path": p, "first_diff": first, "giga_len": len(g), "ref_len": len(r), "roundtrip": roundtrip})
        rows.append({"path": p, "blob_sha256": sha(d), "bytes": len(d), "tokens": len(g), "ids_sha256": ids_digest(g)})

    manifest = [{"path": r["path"], "blob_sha256": r["blob_sha256"], "bytes": r["bytes"]} for r in rows]
    batch_sha = sha("".join(f"{m['path']}\0{m['blob_sha256']}\n" for m in manifest).encode())
    (out / "batch.json").write_text(json.dumps({"repo_rev": args.rev, "batch_sha256": batch_sha, "files": manifest}, indent=1) + "\n")
    (out / "tokens.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    verdict = {"tokenizer_json_sha256": sha(tok_json), "gigatoken": importlib.metadata.version("gigatoken"),
               "reference": f"tokenizers {tokenizers.__version__}", "documents": len(rows),
               "tokens": sum(r["tokens"] for r in rows), "identical": not mismatches, "mismatches": mismatches}
    (out / "parity.json").write_text(json.dumps(verdict, indent=1) + "\n")

    # Débit : mesure hors empreinte, sur le lot recopié --repeat fois, après un passage de chauffe.
    big = texts * max(1, args.repeat)
    nbytes = sum(len(d) for d in docs) * max(1, args.repeat)
    giga.encode_batch(texts); ref.encode_batch(texts)
    t0 = time.perf_counter(); giga.encode_batch(big); tg = time.perf_counter() - t0
    t0 = time.perf_counter(); ref.encode_batch(big); tr = time.perf_counter() - t0
    metrics = {"batch_sha256": batch_sha, "bytes_timed": nbytes, "repeat": args.repeat, "cpus": os.cpu_count(),
               "gigatoken_seconds": round(tg, 4), "reference_seconds": round(tr, 4),
               "gigatoken_MBps": round(nbytes / tg / 1e6, 2), "reference_MBps": round(nbytes / tr / 1e6, 2),
               "speedup": round(tr / tg, 2), "identical": not mismatches}
    print(json.dumps(metrics), file=sys.stderr)
    if args.metrics:
        with open(args.metrics, "a") as f:
            f.write(json.dumps(metrics) + "\n")
    return 0 if not mismatches else 3


if __name__ == "__main__":
    sys.exit(main())
