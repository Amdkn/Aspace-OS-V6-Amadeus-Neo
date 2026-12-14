#!/usr/bin/env python3
"""Porte GO de V6 (ADR 0030) : dit si une PR touche ce qui demande un GO d'Amadeus, et si ce GO est donné.

  go_gate.py FILES_JSON [--events EVENTS_JSON --owner LOGIN] [--rules go_rules.json]
FILES_JSON : la réponse de l'API GitHub pulls/N/files (filename, status, patch).
EVENTS_JSON : la réponse issues/N/events ; le GO est le libellé authority:s0 posé par LOGIN.
Écrit un verdict JSON sur la sortie standard. Ne lit aucun code de la PR, n'exécute rien.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_rules(path=os.path.join(HERE, "go_rules.json")):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def patch_lines(patch, sign):
    out = []
    for line in (patch or "").splitlines():
        if line.startswith(sign) and not line.startswith(sign * 3):
            out.append(line[1:])
    return out


def hits(files, rules):
    found = []
    for f in files:
        names = [f.get("filename", "")] + ([f["previous_filename"]] if f.get("previous_filename") else [])
        status = f.get("status", "modified")
        for r in rules["rules"]:
            if not any(n.startswith(p) for n in names for p in r["paths"]):
                continue
            if "statuses" in r and status not in r["statuses"]:
                continue
            if "added_line" in r:
                if "patch" not in f and status != "removed":
                    if r["id"] != "G4":
                        found.append({"rule": r["id"], "label": r["label"], "file": f["filename"], "why": "diff trop grand pour être lu"})
                    continue
                rx = re.compile(r["added_line"])
                added = [l for l in patch_lines(f.get("patch"), "+") if rx.search(l)]
                if not added:
                    continue
                if "removed_line" in r:
                    rrx = re.compile(r["removed_line"])
                    if not any(rrx.search(l) for l in patch_lines(f.get("patch"), "-")):
                        continue
                found.append({"rule": r["id"], "label": r["label"], "file": f["filename"], "why": added[0].strip()[:120] if r["id"] != "G4" else "motif de secret"})
            else:
                found.append({"rule": r["id"], "label": r["label"], "file": f["filename"], "why": status})
    return found


def go_given(events, owner, label):
    """Le GO tient si le dernier geste sur le libellé est sa pose par le propriétaire."""
    last = None
    for e in events or []:
        if e.get("event") in ("labeled", "unlabeled") and (e.get("label") or {}).get("name") == label:
            last = e
    return bool(last and last["event"] == "labeled" and (last.get("actor") or {}).get("login") == owner)


def verdict(files, events=None, owner=None, rules=None):
    rules = rules or load_rules()
    h = hits(files, rules)
    given = go_given(events, owner, rules["go_label"]) if owner else False
    return {"go_required": bool(h), "go_given": given, "may_auto_merge": (not h) or given,
            "go_label": rules["go_label"], "hits": h}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("files")
    ap.add_argument("--events")
    ap.add_argument("--owner")
    ap.add_argument("--rules", default=os.path.join(HERE, "go_rules.json"))
    a = ap.parse_args(argv)
    with open(a.files, encoding="utf-8") as f:
        files = json.load(f)
    if files and isinstance(files[0], list):  # gh api --paginate --slurp
        files = [x for page in files for x in page]
    events = None
    if a.events:
        with open(a.events, encoding="utf-8") as f:
            events = json.load(f)
        if events and isinstance(events[0], list):
            events = [x for page in events for x in page]
    print(json.dumps(verdict(files, events, a.owner, load_rules(a.rules)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
