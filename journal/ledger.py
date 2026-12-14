#!/usr/bin/env python3
"""Journal V6 en ajout seul, chaîné par empreintes (ADR 0028).

Chaque événement est une ligne JSON canonique dans journal/events/AAAA-MM.jsonl :
  {"seq", "ts", "actor", "kind", "subject", "payload", "prev", "hash"}
hash = sha256 du JSON canonique de l'événement sans "hash" ; prev = hash du précédent.

On ne corrige jamais une ligne : on ajoute un événement "correction" qui cite l'empreinte visée.

Commandes :
  ledger.py append --actor A --kind K --subject S [--payload JSON]
  ledger.py verify                      # chaîne, schéma, règles bloquantes
  ledger.py verify-append-only --base REF   # rien de modifié ni supprimé depuis REF
  ledger.py report                      # invariants L0 (ADR 0019), signalés sans bloquer
Bibliothèque standard uniquement.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EVENTS = os.path.join(ROOT, "journal", "events")
GENESIS = "0" * 64
KINDS = {"adr", "decision", "go", "mission", "receipt", "note", "correction"}
ACTORS = {"amadeus", "claude", "antigravity", "muse", "dot", "chatgpt", "gemini", "ci"}
KEYS = ["seq", "ts", "actor", "kind", "subject", "payload", "prev", "hash"]
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FILE = re.compile(r"^\d{4}-\d{2}\.jsonl$")
# Dépôt public : aucun secret, aucune donnée brute d'historique (ADR 0006, 0016, 0025).
FORBIDDEN = [
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "jeton GitHub"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "clé d'API"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "clé AWS"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "JWT"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "clé privée"),
    (re.compile(r"youtube\.com/watch|youtu\.be/", re.I), "lien d'historique YouTube"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "adresse électronique"),
]
FORBIDDEN_KEYS = {"password", "secret", "token", "api_key", "apikey", "private_key"}


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(event):
    body = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def files(root=EVENTS):
    if not os.path.isdir(root):
        return []
    return sorted(f for f in os.listdir(root) if f.endswith(".jsonl"))


def load(root=EVENTS):
    out = []
    for name in files(root):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if line.strip():
                    out.append((name, n, line.rstrip("\n")))
    return out


def walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v)


def check_event(ev):
    """Règles bloquantes d'un événement isolé. Renvoie la liste des fautes."""
    errs = []
    if list(ev.keys()) != KEYS and sorted(ev.keys()) != sorted(KEYS):
        errs.append("champs attendus : " + ", ".join(KEYS))
        return errs
    if not isinstance(ev["seq"], int) or ev["seq"] < 1:
        errs.append("seq doit être un entier >= 1")
    if not isinstance(ev["ts"], str) or not TS.match(ev["ts"]):
        errs.append("ts doit être en UTC, forme AAAA-MM-JJTHH:MM:SSZ")
    if ev["actor"] not in ACTORS:
        errs.append("acteur inconnu : %r (invariant 4 : toute action est attribuable)" % ev["actor"])
    if ev["kind"] not in KINDS:
        errs.append("type inconnu : %r" % ev["kind"])
    if not isinstance(ev["subject"], str) or not ev["subject"].strip():
        errs.append("subject vide")
    if not isinstance(ev["payload"], dict):
        errs.append("payload doit être un objet")
    else:
        bad = {k.lower() for k in walk_keys(ev["payload"])} & FORBIDDEN_KEYS
        if bad:
            errs.append("clés interdites dans un dépôt public : " + ", ".join(sorted(bad)))
    text = canonical({k: ev[k] for k in ("subject", "payload")})
    for rx, label in FORBIDDEN:
        if rx.search(text):
            errs.append("donnée interdite dans un dépôt public : " + label)
    if ev["kind"] == "correction" and not re.fullmatch(r"[0-9a-f]{64}", str(ev["payload"].get("corrects", "")) if isinstance(ev["payload"], dict) else ""):
        errs.append("une correction cite l'empreinte corrigée dans payload.corrects")
    if ev.get("hash") != digest(ev):
        errs.append("empreinte fausse : la ligne a été modifiée après écriture")
    return errs


def verify(root=EVENTS):
    errs, prev, seq, seen, prev_ts = [], GENESIS, 0, set(), ""
    for name in files(root):
        if not FILE.match(name):
            errs.append("%s : nom de fichier attendu AAAA-MM.jsonl" % name)
    for name, n, line in load(root):
        where = "%s:%d" % (name, n)
        try:
            ev = json.loads(line)
        except ValueError:
            errs.append(where + " : JSON illisible")
            continue
        if not isinstance(ev, dict):
            errs.append(where + " : un événement est un objet")
            continue
        if line != canonical(ev):
            errs.append(where + " : la ligne n'est pas en JSON canonique")
        errs += [where + " : " + e for e in check_event(ev)]
        if ev.get("prev") != prev:
            errs.append(where + " : chaîne rompue (prev ne cite pas l'événement précédent)")
        if ev.get("seq") != seq + 1:
            errs.append(where + " : seq attendu %d" % (seq + 1))
        if isinstance(ev.get("ts"), str):
            if ev["ts"] < prev_ts:
                errs.append(where + " : horodatage antérieur au précédent")
            if not name.startswith(ev["ts"][:7]):
                errs.append(where + " : l'événement doit aller dans %s.jsonl" % ev["ts"][:7])
            prev_ts = max(prev_ts, ev["ts"])
        if ev.get("kind") == "correction" and isinstance(ev.get("payload"), dict) and ev["payload"].get("corrects") not in seen:
            errs.append(where + " : la correction cite une empreinte absente du journal")
        prev = ev.get("hash", prev)
        seq = ev.get("seq", seq) if isinstance(ev.get("seq"), int) else seq
        seen.add(ev.get("hash"))
    return errs


def git_show(ref, path):
    r = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (ref, path)], capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def verify_append_only(base, root=EVENTS):
    """Chaque fichier présent à `base` doit être un préfixe exact du fichier actuel."""
    r = subprocess.run(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", base, "--", "journal/events/"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return ["référence de base introuvable : %s" % base]
    errs = []
    for path in r.stdout.split():
        if not path.endswith(".jsonl"):
            continue
        old = git_show(base, path) or ""
        cur_path = os.path.join(ROOT, path)
        if not os.path.exists(cur_path):
            errs.append("%s : fichier du journal supprimé" % path)
            continue
        with open(cur_path, encoding="utf-8") as f:
            cur = f.read()
        if not cur.startswith(old):
            errs.append("%s : une ligne déjà écrite a été modifiée ou retirée" % path)
    return errs


def report(root=EVENTS):
    """Invariants L0 proposés (ADR 0019), non ratifiés : signalés, jamais bloquants."""
    notes = []
    for name, n, line in load(root):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        where = "%s:%d" % (name, n)
        if ev.get("kind") == "decision" and not p.get("source"):
            notes.append(where + " : invariant 2, décision sans source durable (payload.source)")
        if ev.get("kind") == "go" and not p.get("quote"):
            notes.append(where + " : GO sans citation de la parole d'Amadeus (payload.quote)")
        if ev.get("kind") == "mission" and not p.get("checkpoint"):
            notes.append(where + " : invariant 3, mission sans point de reprise (payload.checkpoint)")
    return notes


def append(actor, kind, subject, payload, ts=None, root=EVENTS):
    rows = load(root)
    last = json.loads(rows[-1][2]) if rows else None
    ts = ts or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ev = {"seq": (last["seq"] + 1) if last else 1, "ts": ts, "actor": actor, "kind": kind,
          "subject": subject, "payload": payload, "prev": last["hash"] if last else GENESIS}
    ev["hash"] = digest(ev)
    errs = check_event(ev)
    if last and ts < last["ts"]:
        errs.append("horodatage antérieur au dernier événement")
    if kind == "correction" and payload.get("corrects") not in {json.loads(r[2]).get("hash") for r in rows}:
        errs.append("la correction cite une empreinte absente du journal")
    if errs:
        raise ValueError("; ".join(errs))
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, ts[:7] + ".jsonl"), "a", encoding="utf-8") as f:
        f.write(canonical(ev) + "\n")
    return ev


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append")
    a.add_argument("--actor", required=True)
    a.add_argument("--kind", required=True)
    a.add_argument("--subject", required=True)
    a.add_argument("--payload", default="{}")
    sub.add_parser("verify")
    b = sub.add_parser("verify-append-only")
    b.add_argument("--base", required=True)
    sub.add_parser("report")
    args = ap.parse_args(argv)
    if args.cmd == "append":
        try:
            ev = append(args.actor, args.kind, args.subject, json.loads(args.payload))
        except ValueError as e:
            print("refusé : %s" % e, file=sys.stderr)
            return 1
        print(ev["hash"])
        return 0
    if args.cmd == "report":
        for n in report():
            print("signalé :", n)
        return 0
    errs = verify() if args.cmd == "verify" else verify_append_only(args.base)
    for e in errs:
        print("bloquant :", e, file=sys.stderr)
    if not errs:
        print("journal intègre (%d événements)" % len(load()))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
