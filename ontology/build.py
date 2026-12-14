#!/usr/bin/env python3
"""Projette le dépôt V6 dans l'ontologie (ADR 0029) et la valide.

  build.py            valide puis écrit ontology/instances.json (non versionné : c'est une projection)
  build.py --check    valide seulement ; échoue si l'ontologie est incohérente
Déterministe, bibliothèque standard uniquement, aucune donnée privée lue.
"""
import ast, glob, json, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "ontology", "instances.json")
ASSETS = [("constitution", "01", "Constitution", "docs/"), ("workgraph", "02", "WorkGraph", "Supabase aspace_v6"),
          ("memory_fabric", "03", "Memory Fabric", "dépôt et registre privé"), ("holon_registry", "04", "Holon Registry", "dépôt"),
          ("capability_bridge", "05", "Capability Bridge", "dépôt et runtime local"), ("execution_engine", "06", "Execution Engine", "Supabase et runtimes"),
          ("evidence_engine", "07", "Evidence Engine", "dépôt et CI")]
AGENT_ROLES = {"amadeus": "propriétaire, seul arbitre", "claude": "vérificateur et chef de projet", "antigravity": "constructeur",
               "muse": "orchestration WorkGraph", "dot": "lecture seule sur V6", "chatgpt": "constructeur",
               "gemini": "planificateur", "ci": "juge automatique"}


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def load_json(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)


def adrs():
    out, links = [], []
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "adr", "[0-9][0-9][0-9][0-9]-*.md"))):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        head = re.search(r"^# ADR (\d{4}) — (.+)$", text, re.M)
        meta = re.search(r"^Date : (\S+) · Statut : (.+)$", text, re.M)
        if not head or not meta:
            raise SystemExit("%s : titre ou ligne Date/Statut illisible" % rel(path))
        num = head.group(1)
        status = meta.group(2).strip()
        low = status.lower()
        aid = "adr:" + num
        out.append({"id": aid, "number": num, "title": head.group(2).strip(), "date": meta.group(1),
                    "status": status, "ratified": low.startswith("adoptée"), "path": rel(path)})
        for key, link in (("amende", "adr_amends_adr"), ("remplace", "adr_replaces_adr")):
            m = re.search(key + r" : ([^·]+)", low)
            if m:
                for n in re.findall(r"\d{4}", m.group(1)):
                    links.append({"type": link, "from": aid, "to": "adr:" + n})
        body = text[meta.end():]
        for n in sorted(set(re.findall(r"ADR (\d{4})", body)) - {num}):
            links.append({"type": "adr_cites_adr", "from": aid, "to": "adr:" + n})
    return out, links


def themes():
    path = os.path.join(ROOT, "estate", "conversations", "youtube_themes.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    version, rows = None, []
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "TAXONOMY_VERSION":
            version = ast.literal_eval(node.value)
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "TAXONOMY":
            for elt in node.value.elts:
                rows.append((ast.literal_eval(elt.elts[0]), ast.literal_eval(elt.elts[1])))
    return [{"id": "theme:%s" % s, "theme": t, "taxonomy": version} for t, s in rows]


def journal():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "journal", "events", "*.jsonl"))):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    out.append(json.loads(line))
    return out


def build():
    objects, links = {}, []
    objects["asset"] = [{"id": "asset:" + a, "number": n, "name": name, "seat": seat} for a, n, name, seat in ASSETS]
    objects["agent"] = [{"id": "agent:" + a, "role": r} for a, r in AGENT_ROLES.items()]
    objects["adr"], adr_links = adrs()
    links += adr_links
    prim = load_json("registry/primitives_v5.json")["primitives"]
    objects["primitive"] = [{"id": "primitive:" + p["id"], "name": p["name"], "value": p["value"], "v6_status": p["v6_status"]} for p in prim]
    for p in prim:
        links.append({"type": "primitive_serves_asset", "from": "primitive:" + p["id"], "to": "asset:" + p["asset"]})
        links.append({"type": "primitive_held_by", "from": "primitive:" + p["id"], "to": "agent:" + p["holder"]})
    mods = load_json("registry/modules_v5.json")
    objects["chain"] = [{"id": "chain:" + k, "name": v} for k, v in sorted(mods["chains"].items())]
    objects["module"] = [{"id": "module:" + m["repo"], "verdict": m["verdict"], "license": m["license"], "wave": m["wave"]} for m in mods["modules"]]
    for m in mods["modules"]:
        mid = "module:" + m["repo"]
        links += [{"type": "module_carries_primitive", "from": mid, "to": "primitive:" + p} for p in m["primitives"]]
        links += [{"type": "module_feeds_chain", "from": mid, "to": "chain:%s" % c} for c in m["chains"]]
        if m.get("asset"):
            links.append({"type": "module_serves_asset", "from": mid, "to": "asset:" + m["asset"]})
    objects["theme"] = themes()
    events = journal()
    objects["journal_event"] = [{"id": "event:" + e["hash"][:16], "seq": e["seq"], "kind": e["kind"], "actor": e["actor"], "ts": e["ts"]} for e in events]
    for e in events:
        eid = "event:" + e["hash"][:16]
        links.append({"type": "event_by_agent", "from": eid, "to": "agent:" + e["actor"]})
        src = e["payload"].get("source", "") if isinstance(e["payload"], dict) else ""
        m = re.match(r"docs/adr/(\d{4})-", src)
        if m:
            links.append({"type": "event_cites_adr", "from": eid, "to": "adr:" + m.group(1)})
    objects["mission"] = []
    links.sort(key=lambda l: (l["type"], l["from"], l["to"]))
    counts = {k: len(v) for k, v in sorted(objects.items())}
    counts["links"] = len(links)
    return {"schema": "aspace.v6.ontology-instances.v1", "generated_by": "ontology/build.py", "counts": counts,
            "objects": dict(sorted(objects.items())), "links": links}


def validate(inst, schema):
    errs, warns, ids = [], [], {}
    for t, items in inst["objects"].items():
        if t not in schema["object_types"]:
            errs.append("type d'objet hors schéma : " + t)
            continue
        for o in items:
            for k in schema["object_types"][t]["required"]:
                if k not in o:
                    errs.append("%s : champ requis absent %s" % (o.get("id"), k))
            if o["id"] in ids:
                errs.append("identifiant en double : " + o["id"])
            ids[o["id"]] = t
    for l in inst["links"]:
        spec = schema["link_types"].get(l["type"])
        if not spec:
            errs.append("type de lien hors schéma : " + l["type"])
            continue
        for end in ("from", "to"):
            if ids.get(l[end]) != spec[end]:
                if l["type"] == "adr_cites_adr" and end == "to" and l["to"] not in ids:
                    warns.append("%s cite %s, absent du dépôt" % (l["from"], l["to"]))
                    continue
                errs.append("%s : %s %s n'est pas un objet %s connu" % (l["type"], end, l[end], spec[end]))
    for name, a in schema["action_types"].items():
        if a["on"] not in schema["object_types"]:
            errs.append("action %s sur un type inconnu" % name)
        for who in a["by"]:
            if "agent:" + who not in ids:
                errs.append("action %s : acteur inconnu %s" % (name, who))
        if a["requires_go"] and a["by"] != ["amadeus"]:
            errs.append("action %s : un GO n'appartient qu'à Amadeus" % name)
    return errs, warns


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def main(argv):
    with open(os.path.join(ROOT, "ontology", "schema.json"), encoding="utf-8") as f:
        schema = json.load(f)
    inst = build()
    errs, warns = validate(inst, schema)
    for w in warns:
        print("signalé :", w)
    for e in errs:
        print("bloquant :", e, file=sys.stderr)
    if errs:
        return 1
    if "--check" in argv:
        print("ontologie cohérente : " + ", ".join("%s %d" % kv for kv in inst["counts"].items()))
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(dump(inst))
    print("ontologie écrite : " + ", ".join("%s %d" % kv for kv in inst["counts"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
