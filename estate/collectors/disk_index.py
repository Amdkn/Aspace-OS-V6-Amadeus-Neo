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
"""
import argparse, datetime, hashlib, json, os, pathlib, sys

ALLOWED = ("size", "modified", "extension", "content_sha256")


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
    a.add_argument("--root", required=True, action="append")
    a.add_argument("--machine", required=True)
    a.add_argument("--index", required=True)
    a.add_argument("--sql", required=True)
    a.add_argument("--manifest", required=True)
    a.add_argument("--exclude", action="append", default=[], help="préfixe de chemin à ne pas parcourir")
    args = a.parse_args()
    observed = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    entries, unreadable = [], 0
    excludes = [os.path.normcase(os.path.abspath(e)) for e in args.exclude]
    for root in args.root:
        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
            dirnames[:] = [d for d in dirnames
                           if not any(os.path.normcase(os.path.abspath(os.path.join(dirpath, d))).startswith(x) for x in excludes)]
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
                entries.append({"path": os.path.abspath(full), "size": st.st_size,
                                "modified": datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds"),
                                "extension": pathlib.PurePath(name).suffix.lower()[:16] or None,
                                "content_sha256": digest})
    entries.sort(key=lambda e: e["path"])
    lines = [json.dumps(e, ensure_ascii=False, sort_keys=True) for e in entries]
    pathlib.Path(args.index).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    root_sha = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    scope = f"machine:{args.machine}"
    sql = ["BEGIN;"]
    for e in entries:
        native = hashlib.sha256(e["path"].encode()).hexdigest()
        aid = asset_id("disk", scope, native)
        meta = {k: e[k] for k in ALLOWED}
        sql.append(f"INSERT INTO aspace_v6.asset(id,provider,scope,native_id,identity_quality,kind) VALUES "
                   f"({q(aid)},'disk',{q(scope)},{q(native)},'native_id','file') ON CONFLICT DO NOTHING;")
        sql.append(f"INSERT INTO aspace_v6.observation(id,asset_id,observed_at,name,state,source_ref,source_digest) VALUES "
                   f"({q('observation:' + h([aid, observed, e['content_sha256']]))},{q(aid)},{q(observed)},{q('file ' + (e['extension'] or 'sans extension') + ' ' + str(e['size']) + ' octets')},"
                   f"'indexed',{q('disk-index:' + root_sha + '#' + json.dumps(meta, sort_keys=True))},{q(e['content_sha256'])}) ON CONFLICT DO NOTHING;")
    sql.append(f"INSERT INTO aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) VALUES "
               f"({q('coverage:' + h(['disk', scope, observed]))},{q(scope)},'partial',{q(f'files={len(entries)} unreadable={unreadable} roots={len(args.root)} excludes={len(args.exclude)}; owner promotes to complete')},"
               f"{q('disk-index:' + root_sha)},{q(observed)}) ON CONFLICT DO NOTHING;")
    sql.append("COMMIT;")
    pathlib.Path(args.sql).write_text("\n".join(sql) + "\n", encoding="utf-8")
    manifest = {"machine": args.machine, "observed_at": observed, "files": len(entries), "unreadable": unreadable,
                "bytes": sum(e["size"] for e in entries), "index_root_sha256": root_sha,
                "asset_metadata": list(ALLOWED), "names_leave_machine": False}
    pathlib.Path(args.manifest).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
