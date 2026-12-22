"""Evidence-bound local recall over an admitted estate archive listing."""
import argparse
import hashlib
import json
import re
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from memory_archive import digest, safe_name

EXT={".md",".txt",".rst",".adoc",".json",".jsonl",".yaml",".yml",".toml",".org",".csv",".log",".py",".sql"}
MAX_BYTES=2*1024*1024
def normalized(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def tokens(s):
    return re.findall(r"[\w]+",normalized(s))
def recall(root,receipts,rows,query,limit):
    terms=set(tokens(query))
    if not terms or not 1<=limit<=100: raise ValueError("query or limit invalid")
    phrase=" ".join(tokens(query))
    index={}
    for row in rows:
        key=(row["root_label"],row["relpath"])
        if key in index: raise ValueError("duplicate index identity")
        index[key]=row
    found=set(); labels=set(); counts=Counter(); hits={}
    for receipt in sorted(receipts,key=lambda r:r["label"]):
        label=receipt["label"]
        if label in labels: raise ValueError("duplicate receipt")
        labels.add(label)
        directory=receipt.get("directory")
        if directory and (not safe_name(directory) or "/" in directory): raise ValueError("unsafe directory")
        base=root/(directory or ".")
        if base.resolve() not in (root.resolve(),root.resolve()/str(directory)): raise ValueError("escaped directory")
        name=receipt["archive"]
        if not safe_name(name) or "/" in name: raise ValueError("unsafe archive")
        archive=base/name
        if archive.is_symlink() or digest(archive)!=receipt["sha256"].lower(): raise ValueError("archive digest mismatch")
        with zipfile.ZipFile(archive) as z:
            for info in sorted(z.infolist(),key=lambda x:x.filename):
                if info.is_dir(): continue
                key=(label,info.filename)
                row=index.get(key)
                if not row or key in found or not safe_name(info.filename): raise ValueError("archive/index mismatch")
                found.add(key)
                if row["size"]!=info.file_size: raise ValueError("size mismatch")
                if info.file_size>MAX_BYTES: counts["oversized"]+=1; continue
                if Path(info.filename).suffix.lower() not in EXT and Path(info.filename).name.upper() not in {"LICENSE","README"}:
                    counts["non_text"]+=1; continue
                data=z.read(info)
                sha=hashlib.sha256(data).hexdigest()
                if sha!=row["content_sha256"]: raise ValueError("member digest mismatch")
                try: body=data.decode("utf-8-sig")
                except UnicodeDecodeError: counts["decode_refused"]+=1; continue
                if chr(0) in body: counts["non_text"]+=1; continue
                counts["searched"]+=1
                if body.isascii() and not all(term in body.lower() for term in terms): continue
                path_terms=set(tokens(info.filename))
                for number,line in enumerate(body.splitlines(),1):
                    if line.isascii() and not all(term in line.lower() for term in terms): continue
                    line_tokens=tokens(line)
                    if not terms.issubset(line_tokens): continue
                    counts["matching_lines"]+=1
                    rank=(int(phrase in " ".join(line_tokens)),len(terms & path_terms))
                    item=dict(source=receipt.get("source_repo",receipt.get("source_module",label)),source_label=label,
                              commit=receipt["sha"],path=info.filename,sha256=sha,line=number,excerpt=line[:500],rank=list(rank),source_count=1)
                    k=(sha,number)
                    old=hits.get(k)
                    if old:
                        old["source_count"]+=1
                        if tuple(old["rank"])<rank:
                            item["source_count"]=old["source_count"]; hits[k]=item
                    else: hits[k]=item
    if found!=set(index): raise ValueError("missing archive members")
    ordered=sorted(hits.values(),key=lambda x:(-x["rank"][0],-x["rank"][1],x["source_label"],x["path"],x["line"]))
    return dict(query=query,coverage="partial",counts=dict(counts),unique_hits=len(ordered),hits=ordered[:limit])

def select_scope(receipts,rows,labels):
    if not labels: return receipts,rows
    selected=set(labels)
    if not selected.issubset({r["label"] for r in receipts}):
        raise ValueError("unknown source label")
    return ([r for r in receipts if r["label"] in selected],
            [r for r in rows if r["root_label"] in selected])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipts",required=True,type=Path)
    p.add_argument("--listing",required=True,type=Path)
    p.add_argument("--query",required=True)
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--source",action="append",default=[],help="exact admitted source label; repeat for multiple")
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    repo=Path(__file__).resolve().parents[2]
    out=a.out.resolve()
    if out.is_relative_to(repo): raise ValueError("private output must stay outside checkout")
    receipts=json.loads(a.receipts.read_text(encoding="utf-8-sig"))
    rows=[json.loads(line) for line in a.listing.read_text(encoding="utf-8").splitlines() if line.strip()]
    receipts,rows=select_scope(receipts,rows,a.source)
    result=recall(a.receipts.parent,receipts,rows,a.query,a.limit)
    if a.source: result["source_scope"]=sorted(set(a.source))
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=out.with_suffix(out.suffix+".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf-8")
    tmp.replace(out)
    print(json.dumps({k:v for k,v in result.items() if k not in ("query","hits")}))
if __name__=="__main__": main()

