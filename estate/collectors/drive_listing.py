#!/usr/bin/env python3
"""W04-M01: turn Google Drive file metadata into a disk_index.py --listing file.

Input (metadata only, never content), read by the caller through the Drive API or connector:
  --roots ROOTS.json   {"roots": [{"root_label": "drive:V5", "folder_id": "..."}, ...]}
  --files FILES.jsonl  one Drive file object per line (Drive API v3 or connector field names):
                       id, parentId | parents[0], title | name, mimeType, fileSize | size,
                       modifiedTime, sha256Checksum, md5Checksum (both optional)
Output: one listing line per non-folder file under a root: root_label, relpath (folder titles
joined by '/'), size, modified, content_sha256 / content_md5 when Drive gives them, remote_id, mime.
The same item repeated across result pages is kept once; an item whose parent chain does not
reach a root, or a repeated id with different metadata, fails the run. Two files with the same
title in one folder (Drive allows it) get their Drive id appended to the second relpath.
Usage: drive_listing.py --roots roots.json --files files.jsonl --out listing.jsonl
"""
import argparse, json, sys

FOLDER = "application/vnd.google-apps.folder"
KEYS = ("parent", "title", "mime", "size", "modified", "sha256", "md5")


def norm(r):
    parents = r.get("parents") or []
    size = r.get("fileSize", r.get("size"))
    return {"id": r["id"], "parent": r.get("parentId") or (parents[0] if parents else None),
            "title": r.get("title", r.get("name")), "mime": r.get("mimeType"),
            "size": int(size) if size not in (None, "") else None, "modified": r.get("modifiedTime"),
            "sha256": r.get("sha256Checksum"), "md5": r.get("md5Checksum")}


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--roots", required=True)
    a.add_argument("--files", required=True)
    a.add_argument("--out", required=True)
    args = a.parse_args()
    roots = {r["folder_id"]: r["root_label"] for r in json.load(open(args.roots, encoding="utf-8"))["roots"]}
    items = {}
    for n, line in enumerate(open(args.files, encoding="utf-8"), 1):
        if not line.strip():
            continue
        it = norm(json.loads(line))
        old = items.get(it["id"])
        if old and any(old[k] != it[k] for k in KEYS):
            sys.exit(f"{args.files}:{n}: item {it['id']} seen twice with different metadata")
        items[it["id"]] = it
    folders = {i: it for i, it in items.items() if it["mime"] == FOLDER}

    def locate(it):
        parts, p, hops = [it["title"]], it["parent"], 0
        while p not in roots:
            f = folders.get(p)
            if f is None or hops > 256:
                return None, None
            parts.append(f["title"]); p = f["parent"]; hops += 1
        return roots[p], "/".join(reversed([t.replace("/", "∕") for t in parts]))

    out, used, orphans = [], set(), []
    for it in sorted((i for i in items.values() if i["mime"] != FOLDER), key=lambda i: i["id"]):
        label, rel = locate(it)
        if label is None:
            orphans.append(it["id"]); continue
        if (label, rel) in used:
            rel = f"{rel} [{it['id']}]"
        used.add((label, rel))
        row = {"root_label": label, "relpath": rel, "size": it["size"], "modified": it["modified"],
               "remote_id": it["id"], "mime": it["mime"]}
        if it["sha256"]:
            row["content_sha256"] = it["sha256"].lower()
        if it["md5"]:
            row["content_md5"] = it["md5"].lower()
        out.append(row)
    if orphans:
        sys.exit(f"{len(orphans)} item(s) outside every root: {orphans[:5]}")
    out.sort(key=lambda r: (r["root_label"], r["relpath"]))
    with open(args.out, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    labels = {}
    for r in out:
        labels[r["root_label"]] = labels.get(r["root_label"], 0) + 1
    print(json.dumps({"files": len(out), "folders": len(folders), "by_root_label": labels}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
