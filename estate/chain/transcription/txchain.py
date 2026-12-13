#!/usr/bin/env python3
"""W05-M03 : chaîne transcription → normalisation → entités, adressée par contenu et rejouable.

Étapes, dans l'ordre :
  (a) obtain    : sous-titres autorisés quand le lot en consigne l'autorisation, sinon ASR sur l'audio ;
  (b) normalize : nettoyage et découpage en phrases ;
  (c) entities  : extraction d'entités (GLiNER2 quand il est exécutable, sinon un remplaçant déclaré).

Chaque sortie est rangée sous la clé sha256(entrée, étape, version d'étape, modèle, version du modèle,
paramètres). L'entrée de (a) est l'empreinte des octets du fichier source ; l'entrée de (b) et (c) est
l'empreinte de la sortie de l'étape précédente. Changer le modèle de (c) laisse donc intactes les clés de
(a) et (b) : elles sont relues du cache, seule (c) est recalculée — c'est le « sans retraitement ».
Une entrée de cache dont l'empreinte ne correspond plus à son contenu est traitée comme absente.

Chaque passage écrit un manifeste JSONL (un événement par élément et par étape, puis un résumé) avec les
clés, les succès et échecs de cache, les durées et le débit par étape (éléments/s, caractères/s).

Usage : python3 -I estate/chain/transcription/txchain.py --batch LOT/batch.json --config CONFIG.json --work DOSSIER
"""
import argparse, hashlib, json, os, pathlib, platform, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # nécessaire sous python3 -I
import adapters  # noqa: E402

STAGES = ("obtain", "normalize", "entities")
STAGE_VERSIONS = {"obtain": "1", "normalize": "1", "entities": "1"}  # contrat de chaque étape


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cache_key(input_sha, stage, adapter) -> str:
    return sha(canonical({"input_sha256": input_sha, "stage": stage, "stage_version": STAGE_VERSIONS[stage],
                          "model_id": adapter.model_id, "model_version": adapter.version, "params": adapter.params}))


def text_chars(stage, value_in, value_out):
    """Caractères traités par l'étape : texte produit pour (a) et (b), texte lu pour (c)."""
    if stage == "obtain":
        return sum(len(s["text"]) for s in value_out["segments"])
    return value_out["chars"] if stage == "normalize" else value_in["chars"]


class Store:
    """Cache adressé par contenu : DOSSIER/cache/<étape>/<2 premiers>/<clé>.json, écriture atomique."""

    def __init__(self, root: pathlib.Path):
        self.root = root

    def path(self, stage, key):
        return self.root / "cache" / stage / key[:2] / f"{key}.json"

    def get(self, stage, key):
        p = self.path(stage, key)
        if not p.exists():
            return None
        rec = json.loads(p.read_text(encoding="utf-8"))
        if sha(canonical(rec["output"])) != rec["output_sha256"]:
            return None  # entrée altérée : on recalcule plutôt que de propager une sortie fausse
        return rec

    def put(self, stage, key, rec):
        p = self.path(stage, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)


def load_batch(batch_file: pathlib.Path):
    batch = json.loads(batch_file.read_text(encoding="utf-8"))
    base = batch_file.parent
    items = []
    for it in batch["items"]:
        subs, audio = it.get("subtitles"), it.get("audio")
        auth = (subs or {}).get("authorization") or {}
        if subs and auth.get("basis"):
            items.append({"id": it["id"], "source": "subtitles", "path": base / subs["path"], "authorization": auth})
        elif audio:
            why = "sous-titres présents mais sans autorisation consignée" if subs else "pas de sous-titres"
            items.append({"id": it["id"], "source": "audio", "path": base / audio["path"], "fallback_reason": why})
        else:
            items.append({"id": it["id"], "source": None,
                          "excluded": "sous-titres sans autorisation consignée et pas d'audio : rien n'est traité"})
    return batch, items


def run(batch_file, config, work, run_label=None):
    work = pathlib.Path(work)
    store = Store(work)
    batch, items = load_batch(pathlib.Path(batch_file))
    obtain = {"subtitles": adapters.build(config["obtain"]["subtitles"]), "audio": adapters.build(config["obtain"]["asr"])}
    later = {s: adapters.build(config[s]) for s in ("normalize", "entities")}
    needed = {it["source"] for it in items if it["source"]}
    for ad in [obtain[k] for k in needed] + list(later.values()):
        ok, why = ad.available()
        if not ok:  # contrôle préalable : rien n'est calculé ni mis en cache avec une chaîne incomplète
            raise adapters.AdapterUnavailable(f"{ad.stage}/{ad.model_id} : {why}")
    run_id = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{time.time_ns() % 10**6:06d}-{sha(canonical(config))[:8]}"
    manifest = work / "manifests" / f"{run_id}.jsonl"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    events = []
    stats = {s: {"items": 0, "hits": 0, "misses": 0, "compute_seconds": 0.0, "replay_seconds": 0.0,
                 "chars_computed": 0, "chars_replayed": 0, "media_seconds_computed": 0.0} for s in STAGES}
    outputs = {}
    excluded = []

    for it in items:
        if it.get("excluded"):
            excluded.append({"item": it["id"], "reason": it["excluded"]})
            events.append({"run_id": run_id, "item": it["id"], "status": "excluded", "reason": it["excluded"]})
            continue
        raw = it["path"].read_bytes()
        input_sha, value = sha(raw), raw
        for stage in STAGES:
            adapter = obtain[it["source"]] if stage == "obtain" else later[stage]
            key = cache_key(input_sha, stage, adapter)
            t0 = time.perf_counter()
            rec = store.get(stage, key)
            hit = rec is not None
            if not hit:
                out = adapter.run(value)
                rec = {"key": key, "stage": stage, "model_id": adapter.model_id, "model_version": adapter.version,
                       "params": adapter.params, "input_sha256": input_sha, "output": out,
                       "output_sha256": sha(canonical(out))}
                store.put(stage, key, rec)
            dt = time.perf_counter() - t0
            chars = text_chars(stage, value, rec["output"])
            st = stats[stage]
            st["items"] += 1
            if hit:
                st["hits"] += 1; st["replay_seconds"] += dt; st["chars_replayed"] += chars
            else:
                st["misses"] += 1; st["compute_seconds"] += dt; st["chars_computed"] += chars
                if stage == "obtain":
                    st["media_seconds_computed"] += rec["output"].get("media_seconds", 0.0)
            ev = {"run_id": run_id, "item": it["id"], "stage": stage, "source": it["source"],
                  "model_id": adapter.model_id, "model_version": adapter.version, "model_kind": adapter.kind,
                  "key": key, "input_sha256": input_sha, "output_sha256": rec["output_sha256"],
                  "cache": "hit" if hit else "miss", "seconds": round(dt, 6), "chars": chars}
            if stage == "obtain":
                ev["authorization" if it["source"] == "subtitles" else "fallback_reason"] = \
                    it.get("authorization") or it.get("fallback_reason")
            events.append(ev)
            input_sha, value = rec["output_sha256"], rec["output"]
        outputs[it["id"]] = {"output_sha256": input_sha, "entities": value}

    summary_stages = {}
    for stage, st in stats.items():
        cs, rs = st["compute_seconds"], st["replay_seconds"]
        summary_stages[stage] = {
            "items": st["items"], "cache_hits": st["hits"], "cache_misses": st["misses"],
            "hit_ratio": round(st["hits"] / st["items"], 4) if st["items"] else None,
            "compute_seconds": round(cs, 6), "replay_seconds": round(rs, 6),
            "compute_items_per_second": round(st["misses"] / cs, 2) if st["misses"] and cs else None,
            "compute_chars_per_second": round(st["chars_computed"] / cs, 1) if st["misses"] and cs else None,
            "replay_items_per_second": round(st["hits"] / rs, 2) if st["hits"] and rs else None,
            "replay_chars_per_second": round(st["chars_replayed"] / rs, 1) if st["hits"] and rs else None,
        }
        if stage == "obtain" and st["media_seconds_computed"]:
            summary_stages[stage]["media_seconds_computed"] = round(st["media_seconds_computed"], 3)
    used = {"obtain.subtitles": obtain["subtitles"].describe(), "obtain.asr": obtain["audio"].describe(),
            "normalize": later["normalize"].describe(), "entities": later["entities"].describe()}
    summary = {"run_id": run_id, "label": run_label, "record": "summary", "batch": batch.get("batch"),
               "items_total": len(items), "items_processed": len(outputs), "excluded": excluded,
               "config_sha256": sha(canonical(config)), "models": used, "stages": summary_stages,
               "outputs_sha256": sha(canonical(sorted((k, v["output_sha256"]) for k, v in outputs.items()))),
               "per_item_output_sha256": {k: v["output_sha256"] for k, v in sorted(outputs.items())},
               "python": platform.python_version(), "logged_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with manifest.open("w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")
        f.write(json.dumps(summary, ensure_ascii=False, sort_keys=True) + "\n")
    summary["manifest"] = str(manifest)
    summary["events"] = events
    summary["outputs"] = outputs
    return summary


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--batch", required=True, type=pathlib.Path)
    a.add_argument("--config", required=True, type=pathlib.Path)
    a.add_argument("--work", required=True, type=pathlib.Path)
    a.add_argument("--label")
    args = a.parse_args()
    s = run(args.batch, json.loads(args.config.read_text(encoding="utf-8")), args.work, args.label)
    print(json.dumps({k: v for k, v in s.items() if k not in ("events", "outputs")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
