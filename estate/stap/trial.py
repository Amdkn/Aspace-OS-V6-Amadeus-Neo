#!/usr/bin/env python3
"""W06-M02 : rejoue une épreuve STAP deux fois et n'émet la transition que si les deux sorties sont identiques.

Usage : trial.py --asset ID --from 0 --to 2 --revision SHA40 --batch REF --evidence-url https://... -- commande ...
La commande reçoit un dossier de sortie vide dans la variable OUT ; tout ce qu'elle y écrit compte dans l'empreinte.
Sortie : un rapport JSON sur stderr et, si les deux passages concordent, l'INSERT de transition sur stdout.
"""
import argparse, hashlib, json, os, pathlib, subprocess, sys, tempfile, time


def tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(f.relative_to(root).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).hexdigest().encode() + b"\n")
    return h.hexdigest()


def run_once(command: list[str]) -> tuple[str, float, int]:
    with tempfile.TemporaryDirectory(prefix="stap-trial-") as out:
        started = time.monotonic()
        code = subprocess.run(command, env={**os.environ, "OUT": out}, check=False).returncode
        return tree_digest(pathlib.Path(out)), time.monotonic() - started, code


def q(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--asset", required=True)
    a.add_argument("--from", dest="from_level", type=int, required=True)
    a.add_argument("--to", dest="to_level", type=int, required=True)
    a.add_argument("--revision", required=True)
    a.add_argument("--batch", required=True)
    a.add_argument("--evidence-url", required=True)
    a.add_argument("command", nargs=argparse.REMAINDER)
    args = a.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        a.error("commande d'épreuve manquante")
    runs = [run_once(command) for _ in range(2)]
    report = {"asset": args.asset, "from": args.from_level, "to": args.to_level, "revision": args.revision,
              "batch": args.batch, "runs": [{"sha256": d, "seconds": round(s, 3), "exit": c} for d, s, c in runs]}
    same = runs[0][0] == runs[1][0] and runs[0][2] == 0 and runs[1][2] == 0
    report["reproducible"] = same
    print(json.dumps(report), file=sys.stderr)
    if not same:
        return 2
    print("INSERT INTO aspace_v6.stap_level_transition(asset_id,from_level,to_level,revision,batch_ref,trial_command,"
          "run_a_sha256,run_b_sha256,evidence_url) VALUES (" + ",".join([
              q(args.asset), str(args.from_level), str(args.to_level), q(args.revision), q(args.batch),
              q(" ".join(command)), q(runs[0][0]), q(runs[1][0]), q(args.evidence_url)]) + ");")
    return 0


if __name__ == "__main__":
    sys.exit(main())
