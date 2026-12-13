#!/usr/bin/env python3
"""W05-M03 : épreuve de la chaîne transcription → normalisation → entités.

1. Lot synthétique avec le modèle A : tout est calculé ; l'élément sans autorisation ni audio est écarté ;
   l'élément aux sous-titres non autorisés passe par l'ASR.
2. Même lot, étape (c) passée au modèle B : (a) et (b) sont relues à 100 % du cache, (c) seule est recalculée.
3. Retour au modèle A : tout est relu, sortie identique au passage 1.
4. Rejeu à froid dans un cache vide : sortie identique au passage 1 (déterminisme).
5. Entrée de cache altérée : elle est recalculée, pas propagée.
6. Vrais modèles absents : la chaîne refuse, sans repli silencieux ; GLiNER2 refuse sans trial_only.
7. Débit : médiane de passages à froid répétés, par étape, en éléments/s et caractères/s.

Usage : python3 -I estate/tests/test_transcription_chain.py [--evidence estate/chain/results/FICHIER.json]
Affiche « OK W05-M03-CHAIN » si tout passe.
"""
import argparse, hashlib, json, os, pathlib, platform, statistics, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "estate" / "chain" / "transcription"))  # python3 -I n'ajoute pas ce dossier
import adapters, txchain  # noqa: E402

BATCH = ROOT / "estate/tests/fixture_transcription/batch.json"
CONF = ROOT / "estate/chain/transcription"
REPEATS = 25


def conf(name):
    return json.loads((CONF / name).read_text(encoding="utf-8"))


def by_stage(summary):
    keys = {}
    for ev in summary["events"]:
        if ev.get("stage"):
            keys[(ev["item"], ev["stage"])] = ev
    return keys


def hits(summary):
    return {s: (v["cache_hits"], v["cache_misses"]) for s, v in summary["stages"].items()}


def check(cond, msg):
    if not cond:
        raise SystemExit(f"ÉCHEC : {msg}")
    print(f"ok  {msg}")


def public(summary, work):
    """Résumé de passage sans chemins du bac à sable, pour la preuve."""
    s = {k: v for k, v in summary.items() if k not in ("events", "outputs", "manifest")}
    s["manifest"] = os.path.relpath(summary["manifest"], work)
    s["manifest_lines"] = sum(1 for _ in open(summary["manifest"], encoding="utf-8"))
    return s


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--evidence", type=pathlib.Path)
    args = a.parse_args()
    A, B = conf("model_a.json"), conf("model_b.json")
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / "work"
        r1 = txchain.run(BATCH, A, work, "1-modele-A-a-froid")
        check(hits(r1) == {"obtain": (0, 6), "normalize": (0, 6), "entities": (0, 6)},
              f"passage 1 (modèle A) : tout calculé {hits(r1)}")
        check([e["item"] for e in r1["excluded"]] == ["ep06"], "ep06 écarté : sous-titres non autorisés et pas d'audio")
        ev1 = by_stage(r1)
        check(ev1[("ep07", "obtain")]["source"] == "audio" and ev1[("ep07", "obtain")]["model_id"] == "standin-asr-embedded-reference",
              "ep07 : sous-titres non autorisés ignorés, passage par l'ASR")
        check(all(ev1[(i, "obtain")]["source"] == "subtitles" for i in ("ep01", "ep02", "ep03", "ep04")),
              "ep01-ep04 : sous-titres autorisés utilisés")
        for item, out in r1["outputs"].items():
            norm = next(e for e in r1["events"] if e.get("item") == item and e.get("stage") == "normalize")
            text = txchain.Store(work).get("normalize", norm["key"])["output"]["text"]
            bad = [e for e in out["entities"]["entities"] if text[e["start"]:e["end"]] != e["text"]]
            check(not bad, f"{item} : décalages des {out['entities']['count']} entités conformes au texte normalisé")

        r2 = txchain.run(BATCH, B, work, "2-modele-B-changement-etape-c")
        check(hits(r2) == {"obtain": (6, 0), "normalize": (6, 0), "entities": (0, 6)},
              f"passage 2 (modèle B) : (a) et (b) relues à 100 %, (c) recalculée {hits(r2)}")
        ev2 = by_stage(r2)
        check(all(ev2[k]["key"] == ev1[k]["key"] for k in ev1 if k[1] != "entities"),
              "clés de (a) et (b) identiques entre modèle A et modèle B")
        check(all(ev2[k]["key"] != ev1[k]["key"] for k in ev1 if k[1] == "entities"),
              "clés de (c) nouvelles pour le modèle B")
        check(r2["outputs_sha256"] != r1["outputs_sha256"], "sorties du modèle B distinctes de celles du modèle A")

        r3 = txchain.run(BATCH, A, work, "3-retour-modele-A")
        check(hits(r3) == {"obtain": (6, 0), "normalize": (6, 0), "entities": (6, 0)},
              f"passage 3 (retour au modèle A) : tout relu {hits(r3)}")
        check(r3["outputs_sha256"] == r1["outputs_sha256"], "passage 3 : sortie identique au passage 1")

        r4 = txchain.run(BATCH, A, pathlib.Path(tmp) / "froid", "4-modele-A-cache-vide")
        check(hits(r4) == hits(r1) and r4["outputs_sha256"] == r1["outputs_sha256"],
              "passage 4 (cache vide) : tout recalculé, sortie identique au passage 1")

        victim = ev1[("ep03", "normalize")]["key"]
        p = txchain.Store(work).path("normalize", victim)
        rec = json.loads(p.read_text(encoding="utf-8"))
        rec["output"]["text"] += " altéré"
        p.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        r5 = txchain.run(BATCH, A, work, "5-cache-altere")
        check(hits(r5) == {"obtain": (6, 0), "normalize": (5, 1), "entities": (6, 0)}
              and r5["outputs_sha256"] == r1["outputs_sha256"],
              f"passage 5 : l'entrée altérée est recalculée, la sortie reste celle du passage 1 {hits(r5)}")

        real = conf("real_trial.json")
        availability = {}
        for slot, spec in (("obtain.asr", real["obtain"]["asr"]), ("entities", real["entities"])):
            ad = adapters.build(spec)
            availability[ad.model_id] = ad.describe()
        if not any(d["available"] for d in availability.values()):
            try:
                txchain.run(BATCH, real, pathlib.Path(tmp) / "reel", "6-vrais-modeles")
                refused = False
            except adapters.AdapterUnavailable:
                refused = True
            check(refused and not (pathlib.Path(tmp) / "reel" / "cache").exists(),
                  "vrais modèles absents : la chaîne refuse avant tout calcul, sans repli silencieux")
        gl = adapters.build({"model": "gliner2", "version": "1", "params": {"labels": ["lieu"]}})
        try:
            gl.run({"sentences": []}); gl_refused = ""
        except adapters.AdapterUnavailable as e:
            gl_refused = str(e)
        check("licence" in gl_refused, "GLiNER2 refusé sans trial_only, au motif de la licence des poids non confirmée")

        # Débit : passages à froid répétés (modèle A puis modèle B), médiane par étape.
        samples = {"A": {s: [] for s in txchain.STAGES}, "B": {s: [] for s in txchain.STAGES}}
        replay = {s: [] for s in txchain.STAGES}
        for i in range(REPEATS):
            for name, cfg in (("A", A), ("B", B)):
                r = txchain.run(BATCH, cfg, pathlib.Path(tmp) / f"debit-{name}-{i}")
                for s, v in r["stages"].items():
                    samples[name][s].append(v)
            rr = txchain.run(BATCH, A, pathlib.Path(tmp) / f"debit-A-{i}")
            for s, v in rr["stages"].items():
                replay[s].append(v)
        throughput = {}
        for name in ("A", "B"):
            throughput[f"cold_model_{name}"] = {s: {
                "compute_items_per_second_median": round(statistics.median(v["compute_items_per_second"] for v in vals), 1),
                "compute_chars_per_second_median": round(statistics.median(v["compute_chars_per_second"] for v in vals), 1),
                "compute_seconds_median": round(statistics.median(v["compute_seconds"] for v in vals), 6)}
                for s, vals in samples[name].items()}
        throughput["replay_model_A"] = {s: {
            "replay_items_per_second_median": round(statistics.median(v["replay_items_per_second"] for v in vals), 1),
            "replay_chars_per_second_median": round(statistics.median(v["replay_chars_per_second"] for v in vals), 1)}
            for s, vals in replay.items()}
        throughput["repeats"] = REPEATS
        for k, v in throughput.items():
            if k != "repeats":
                print(f"débit {k} : " + ", ".join(f"{s}={next(iter(x.values()))} él/s" for s, x in v.items()))

        runs = [r1, r2, r3, r4, r5]
        evidence = {
            "mission": "V6-W05-M03",
            "title": "Chaîne transcription et extraction (sous-titres autorisés, WhisperX, GLiNER) rejouable",
            "acceptance": "Un lot de test traverse la chaîne sans retraitement au changement de modèle ; débit mesuré et consigné.",
            "date": "2026-12-13",
            "verdict": "OK W05-M03-CHAIN",
            "batch": {"file": "estate/tests/fixture_transcription/batch.json",
                      "sha256": hashlib.sha256(BATCH.read_bytes()).hexdigest(),
                      "items_total": r1["items_total"], "items_processed": r1["items_processed"],
                      "excluded": r1["excluded"], "nature": "synthétique, rédigé pour ce dépôt ; aucune donnée privée"},
            "cache_key": "sha256(input_sha256, étape, version d'étape, modèle, version du modèle, paramètres)",
            "models": {
                "ran": {"obtain.subtitles": "webvtt-parser (lecteur, pas un modèle)",
                        "obtain.asr": "standin-asr-embedded-reference (REMPLAÇANT de WhisperX : lit la transcription embarquée dans le WAV, n'écoute pas le son)",
                        "normalize": "nfc-sentence-merge (code déterministe)",
                        "entities.model_A": "standin-ner-capitalized (REMPLAÇANT de GLiNER)",
                        "entities.model_B": "standin-ner-gazetteer (REMPLAÇANT de GLiNER)"},
                "real_models_ran": [],
                "real_adapters": availability,
                "why_no_real_model": "huggingface.co refusé par le proxy du bac à sable (HTTP 403) : aucun poids WhisperX ni GLiNER2 téléchargeable ; paquets non installés, faute de poids.",
                "gliner_passport": "niveau hypothèse (L0), licence des poids non confirmée — estate/stap/candidates_w06.json"},
            "replay_property": {
                "model_A_to_B": {s: {"hit_ratio": v["hit_ratio"], "recomputed": v["cache_misses"]} for s, v in r2["stages"].items()},
                "upstream_recomputed_on_model_change": 0,
                "back_to_A_identical": r3["outputs_sha256"] == r1["outputs_sha256"],
                "cold_replay_identical": r4["outputs_sha256"] == r1["outputs_sha256"],
                "corrupted_entry_recomputed": hits(r5)["normalize"] == (5, 1)},
            "hit_ratios_per_run": {r["label"]: {s: v["hit_ratio"] for s, v in r["stages"].items()} for r in runs},
            "runs": [public(r, work if r is not r4 else pathlib.Path(tmp) / "froid") for r in runs],
            "throughput": throughput,
            "throughput_caveat": (f"Débits des remplaçants sur {r1['items_processed']} éléments "
                                  f"({sum(e['chars'] for e in r1['events'] if e.get('stage') == 'normalize')} caractères normalisés, "
                                  f"{r1['stages']['obtain'].get('media_seconds_computed')} s de média) : ils mesurent la mécanique "
                                  "de la chaîne et du cache, pas WhisperX ni GLiNER."),
            "environment": {"python": platform.python_version(), "machine": platform.machine(), "cpus": os.cpu_count(),
                            "runner": "python3 -I, bibliothèque standard"},
        }
        if args.evidence:
            args.evidence.parent.mkdir(parents=True, exist_ok=True)
            args.evidence.write_text(json.dumps(evidence, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
            print(f"preuve : {args.evidence} sha256={hashlib.sha256(args.evidence.read_bytes()).hexdigest()}")
    print("OK W05-M03-CHAIN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
