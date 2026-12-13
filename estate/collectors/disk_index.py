#!/usr/bin/env python3
"""W04-M01 : index signé SHA-256 d'un disque ; seules des métadonnées autorisées partent vers asset.

Deux sorties :
  INDEX privé (JSONL, reste sur la machine) : chemin réel, taille, date, extension, SHA-256 du contenu ;
  SQL asset : un actif par fichier, identifié par l'empreinte de son chemin (jamais le nom), avec taille,
             extension et SHA-256 du contenu. Les noms de fichiers ne quittent pas la machine.
Le manifeste donne l'empreinte racine (SHA-256 de l'index trié) et les comptes ; la couverture est 'partial'
tant que le propriétaire ne l'a pas promue, avec les fichiers illisibles comptés.
Bibliothèque standard seulement (Windows, macOS, Linux).

Usage : disk_index.py --root C:\\ --machine Amd-PC --index index.jsonl --sql assets.sql --manifest manifest.json

Générations (W04-M01) :
  --label L (une par --root, dans l'ordre) : l'identité d'un fichier devient sha256("L/chemin relatif"),
            indépendante de l'endroit où la racine est montée ou clonée ; l'index garde le chemin réel ;
  --exclude-name N : nom de dossier ignoré à toute profondeur (.git) ; --exclude reste un préfixe de chemin,
            comparé dossier par dossier (exclure .git n'exclut pas .github) ;
  --listing F : JSONL de fichiers déjà observés ailleurs (export Drive : root_label, relpath, size, modified,
            content_sha256 | content_md5 | rien, remote_id) ; sans SHA-256 fourni, l'empreinte d'observation est
            dérivée (md5 ou métadonnées) et son genre est écrit (digest_kind) ;
  --scope S remplace machine:<machine> ; --provenance clé=valeur va dans le manifeste et la couverture.
"""
import argparse, datetime, hashlib, json, os, pathlib, sys

ALLOWED = ("size", "modified", "extension", "content_sha256")
LISTING_ALLOWED = ALLOWED + ("digest_kind", "content_md5")
HEX64 = frozenset("0123456789abcdef")


def is_sha256(v):
    return isinstance(v, str) and len(v) == 64 and set(v) <= HEX64


def excluded(path, prefixes):
    """Préfixe de chemin comparé dossier par dossier : /r/.git n'exclut pas /r/.github."""
    return any(path == x or path.startswith(x.rstrip(os.sep) + os.sep) for x in prefixes)


def walk_root(root, label, excludes, exclude_names):
    entries, unreadable = [], 0
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = sorted(d for d in dirnames if d not in exclude_names
                             and not excluded(os.path.normcase(os.path.abspath(os.path.join(dirpath, d))), excludes))
        for name in filenames:
            full = os.path.join(dirpath, name)
            try:
                if os.path.islink(full):
                    continue
                st = os.stat(full)
                digest = sha256_file(full)
            except OSError:
                unreadable += 1
                continue
            e = {"path": os.path.abspath(full), "size": st.st_size,
                 "modified": datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds"),
                 "extension": pathlib.PurePath(name).suffix.lower()[:16] or None,
                 "content_sha256": digest}
            if label is not None:
                e["root_label"] = label
                e["relpath"] = pathlib.PurePath(os.path.relpath(full, root)).as_posix()
            entries.append(e)
    return entries, unreadable


def read_listing(path):
    """Fichiers observés hors du disque (ex. export Drive) : seules des métadonnées, jamais le contenu."""
    entries = []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if not line.strip():
            continue
        r = json.loads(line)
        for k in ("root_label", "relpath"):
            if not r.get(k):
                sys.exit(f"{path}:{n}: champ {k} manquant")
        sha, md5 = r.get("content_sha256"), r.get("content_md5")
        if sha is not None and not is_sha256(sha):
            sys.exit(f"{path}:{n}: content_sha256 invalide")
        e = {"path": r["root_label"] + "/" + r["relpath"], "root_label": r["root_label"], "relpath": r["relpath"],
             "size": r.get("size"), "modified": r.get("modified"),
             "extension": pathlib.PurePosixPath(r["relpath"]).suffix.lower()[:16] or None,
             "content_sha256": sha, "content_md5": md5}
        if sha:
            e["digest_kind"], e["source_digest"] = "sha256", sha
        elif md5:
            e["digest_kind"], e["source_digest"] = "md5", hashlib.sha256(("md5:" + md5.lower()).encode()).hexdigest()
        else:
            e["digest_kind"] = "metadata"
            e["source_digest"] = h([r.get("remote_id"), e["path"], e["size"], e["modified"], r.get("mime")])
        for k in ("remote_id", "mime"):
            if r.get(k) is not None:
                e[k] = r[k]
        entries.append(e)
    return entries


def native_of(e):
    if "root_label" in e:
        return hashlib.sha256((e["root_label"] + "/" + e["relpath"]).encode()).hexdigest()
    return hashlib.sha256(e["path"].encode()).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def asset_id(provider, scope, native_id):
    return "asset:" + hashlib.sha256(json.dumps([provider, scope, native_id], separators=(",", ":")).encode()).hexdigest()


def h(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def q(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--root", action="append", default=[])
    a.add_argument("--label", action="append", default=[], help="étiquette de racine, une par --root")
    a.add_argument("--listing", action="append", default=[], help="JSONL de fichiers observés hors disque")
    a.add_argument("--machine")
    a.add_argument("--scope", help="portée de la couverture (défaut machine:<machine>)")
    a.add_argument("--index", required=True)
    a.add_argument("--sql", required=True)
    a.add_argument("--manifest", required=True)
    a.add_argument("--exclude", action="append", default=[], help="préfixe de chemin à ne pas parcourir")
    a.add_argument("--exclude-name", action="append", default=[], help="nom de dossier ignoré à toute profondeur")
    a.add_argument("--provenance", action="append", default=[], help="clé=valeur reprise au manifeste")
    args = a.parse_args()
    if not args.root and not args.listing:
        a.error("--root ou --listing requis")
    if args.label and len(args.label) != len(args.root):
        a.error("--label : une étiquette par --root")
    if not args.scope and not args.machine:
        a.error("--machine ou --scope requis")
    provenance = {}
    for p in args.provenance:
        k, sep, v = p.partition("=")
        if not sep:
            a.error(f"--provenance attend clé=valeur : {p}")
        provenance[k] = v
    observed = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    entries, unreadable = [], 0
    excludes = [os.path.normcase(os.path.abspath(e)) for e in args.exclude]
    names = frozenset(args.exclude_name)
    for i, root in enumerate(args.root):
        found, bad = walk_root(root, args.label[i] if args.label else None, excludes, names)
        entries += found; unreadable += bad
    for listing in args.listing:
        entries += read_listing(listing)
    entries.sort(key=lambda e: e["path"])
    seen = set()
    for e in entries:
        n = native_of(e)
        if n in seen:
            sys.exit(f"identité de fichier en double : {e['path']}")
        seen.add(n)
    lines = [json.dumps(e, ensure_ascii=False, sort_keys=True) for e in entries]
    pathlib.Path(args.index).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    root_sha = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    # Labelled roots also get a digest of (label/relpath, content digest) only: it does not move with the
    # mount point or the clone date, so a fresh clone of the same revision gives the same value.
    labelled = sorted(f"{e['root_label']}/{e['relpath']}\t{e.get('source_digest', e['content_sha256'])}"
                      for e in entries if "root_label" in e)
    content_root = hashlib.sha256("\n".join(labelled).encode()).hexdigest() if labelled else None
    scope = args.scope or f"machine:{args.machine}"
    kinds = {}
    sql = ["BEGIN;"]
    for e in entries:
        native = native_of(e)
        aid = asset_id("disk", scope, native)
        digest = e.get("source_digest", e["content_sha256"])
        kind = e.get("digest_kind", "sha256")
        kinds[kind] = kinds.get(kind, 0) + 1
        meta = {k: e.get(k) for k in (LISTING_ALLOWED if "digest_kind" in e else ALLOWED)}
        size = "taille inconnue" if e["size"] is None else f"{e['size']} octets"
        sql.append(f"INSERT INTO aspace_v6.asset(id,provider,scope,native_id,identity_quality,kind) VALUES "
                   f"({q(aid)},'disk',{q(scope)},{q(native)},'native_id','file') ON CONFLICT DO NOTHING;")
        sql.append(f"INSERT INTO aspace_v6.observation(id,asset_id,observed_at,name,state,source_ref,source_digest) VALUES "
                   f"({q('observation:' + h([aid, observed, digest]))},{q(aid)},{q(observed)},{q('file ' + (e['extension'] or 'sans extension') + ' ' + size)},"
                   f"'indexed',{q('disk-index:' + root_sha + '#' + json.dumps(meta, sort_keys=True))},{q(digest)}) ON CONFLICT DO NOTHING;")
    prov = "".join(f" {k}={v}" for k, v in sorted(provenance.items()))
    digests = " ".join(f"{k}={v}" for k, v in sorted(kinds.items()))
    sql.append(f"INSERT INTO aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) VALUES "
               f"({q('coverage:' + h(['disk', scope, observed]))},{q(scope)},'partial',{q(f'files={len(entries)} unreadable={unreadable} roots={len(args.root)} listings={len(args.listing)} excludes={len(args.exclude)} exclude_names={len(names)} digests[{digests}]{prov}; owner promotes to complete')},"
               f"{q('disk-index:' + root_sha)},{q(observed)}) ON CONFLICT DO NOTHING;")
    sql.append("COMMIT;")
    pathlib.Path(args.sql).write_text("\n".join(sql) + "\n", encoding="utf-8")
    by_label = {}
    for e in entries:
        b = by_label.setdefault(e.get("root_label", ""), {"files": 0, "bytes": 0, "unknown_size": 0})
        b["files"] += 1; b["bytes"] += e["size"] or 0; b["unknown_size"] += e["size"] is None
    manifest = {"machine": args.machine, "scope": scope, "observed_at": observed, "files": len(entries),
                "unreadable": unreadable, "bytes": sum(e["size"] or 0 for e in entries),
                "unknown_size": sum(e["size"] is None for e in entries), "index_root_sha256": root_sha,
                "content_root_sha256": content_root, "digest_kinds": kinds, "by_root_label": by_label, "exclude_names": sorted(names),
                "provenance": provenance, "asset_metadata": list(LISTING_ALLOWED if args.listing else ALLOWED),
                "names_leave_machine": False}
    pathlib.Path(args.manifest).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
