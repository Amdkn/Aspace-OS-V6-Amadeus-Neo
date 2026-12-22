"""Local-only admission of verified memory archives to the estate listing."""
import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def safe_name(name):
    p = PurePosixPath(name)
    return bool(name and not p.is_absolute() and not any(x in ("", ".", "..") for x in name.split("/"))
                and "\\" not in name and ":" not in name and not any(ord(c)<32 for c in name))

def admit(root, receipt):
    label, sha, name = (receipt[k] for k in ("label","sha","archive"))
    if not safe_name(label) or "/" in label or not re.fullmatch(r"[0-9a-f]{40}",sha):
        raise ValueError("invalid source identity")
    if not safe_name(name) or "/" in name:
        raise ValueError("invalid archive basename")
    path = root / name
    if path.is_symlink() or path.resolve().parent != root.resolve() or digest(path) != receipt["sha256"].lower():
        raise ValueError("archive digest or location mismatch")
    sources = receipt.get("sources")
    expected = {x["path"]:x for x in sources} if sources is not None else None
    if expected is not None and len(expected)!=len(sources):
        raise ValueError("duplicate source path")
    rows, prov, seen = [], [], set()
    with zipfile.ZipFile(path) as archive:
        for info in sorted(archive.infolist(),key=lambda x:x.filename):
            if not safe_name(info.filename.rstrip("/")):
                raise ValueError("unsafe member")
            if info.is_dir(): continue
            if info.filename in seen or stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError("duplicate or symlink member")
            seen.add(info.filename)
            h=hashlib.sha256()
            blob=hashlib.sha1(("blob "+str(info.file_size)).encode()+bytes([0]))
            with archive.open(info) as f:
                for chunk in iter(lambda:f.read(1<<20),b""):
                    h.update(chunk); blob.update(chunk)
            if expected is not None:
                x=expected.get(info.filename)
                if not x or x["sha"]!=blob.hexdigest() or x.get("size",info.file_size)!=info.file_size:
                    raise ValueError("Git blob mismatch")
            remote_id=label+"/"+info.filename
            rows.append(dict(root_label=label,relpath=info.filename,size=info.file_size,
                             content_sha256=h.hexdigest(),remote_id=remote_id))
            prov.append(dict(id=remote_id,source_commit=sha,source_path=info.filename,
                             content_sha256=h.hexdigest(),archive_sha256=receipt["sha256"],
                             git_blob_sha=blob.hexdigest() if expected is not None else None,
                             verification="git-blob" if expected is not None else "archive"))
    if len(seen)!=receipt["files"] or (expected is not None and seen!=set(expected)):
        raise ValueError("member count or source coverage mismatch")
    return rows,prov

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipts",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    receipts=json.loads(a.receipts.read_text(encoding="utf-8-sig"))
    rows, entities, refused, labels = [], [], [], set()
    for r in sorted(receipts,key=lambda x:x["label"]):
        try:
            if r["label"] in labels: raise ValueError("duplicate source label")
            labels.add(r["label"])
            directory=r.get("directory")
            if directory is not None and (not safe_name(directory) or "/" in directory):
                raise ValueError("invalid receipt directory")
            source_root=a.receipts.parent / (directory or ".")
            if source_root.resolve().parent != a.receipts.parent.resolve() and source_root.resolve()!=a.receipts.parent.resolve():
                raise ValueError("receipt directory escaped")
            rr, pp=admit(source_root,r)
            rows.extend(rr); entities.extend(pp)
        except (ValueError,KeyError,OSError,zipfile.BadZipFile,RuntimeError) as e:
            refused.append(dict(label=r["label"],reason=str(e)))
    a.output.mkdir(parents=True,exist_ok=True)
    def dump(name,data):
        (a.output/name).write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf-8")
    (a.output/"listing.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False,sort_keys=True)+chr(10) for x in rows),encoding="utf-8")
    dump("provenance.json",{"prefix":{"prov":"http://www.w3.org/ns/prov#","arc":"urn:aspace:archive:","src":"urn:aspace:source:"},
        "entity":{ "arc:"+hashlib.sha256(x["id"].encode()).hexdigest():{"prov:label":x["id"],"arc:sha256":x["content_sha256"],"arc:verification":x["verification"]} for x in entities} | {
        "src:"+hashlib.sha256((x["id"]+"@"+x["source_commit"]).encode()).hexdigest():{"prov:label":x["source_path"],"arc:commit":x["source_commit"],"arc:archive_sha256":x["archive_sha256"],"arc:git_blob_sha":x["git_blob_sha"]} for x in entities},
        "wasDerivedFrom":{"arc:"+str(i):{"prov:generatedEntity":"arc:"+hashlib.sha256(x["id"].encode()).hexdigest(),"prov:usedEntity":"src:"+hashlib.sha256((x["id"]+"@"+x["source_commit"]).encode()).hexdigest()} for i,x in enumerate(entities)}})
    dump("admission.json",{"sources":len(receipts),"accepted":len(receipts)-len(refused),"refused":refused,"files":len(rows),"unique_content":len({x["content_sha256"] for x in rows}),"coverage":"partial"})
    print("accepted",len(receipts)-len(refused),"refused",len(refused),"files",len(rows))
    return bool(refused)
if __name__=="__main__":
    raise SystemExit(main())

