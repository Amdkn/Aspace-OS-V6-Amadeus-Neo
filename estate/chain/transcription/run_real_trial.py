"""W05-M03 : épreuve avec les vrais modèles (WhisperX small int8 CPU, GLiNER2 base).

Usage : python run_real_trial.py DOSSIER  (DOSSIER/lot contient tts01.wav, tts02.wav et leurs .ref.txt).
Trois passages : (1) modèles réels, cache vide ; (2) extracteur d'entités remplacé ; (3) retour au premier.
Écrit DOSSIER/w05-m03-real-run.json.
"""
import hashlib, json, pathlib, platform, re, shutil, sys, time, unicodedata

here = pathlib.Path(__file__).resolve().parent
repo = here.parents[2]
sys.path.insert(0, str(here))
import txchain  # noqa: E402

base = pathlib.Path(sys.argv[1]).resolve()
lot, work = base / "lot", base / "work"

t0 = time.perf_counter()
import whisperx  # noqa: E402
whisperx.load_model("small", "cpu", compute_type="int8", language="fr")  # télécharge les poids une fois
from gliner2 import GLiNER2  # noqa: E402
GLiNER2.from_pretrained("fastino/gliner2-base-v1")
prefetch_s = round(time.perf_counter() - t0, 1)

fx = repo / "estate" / "tests" / "fixture_transcription"
for n in ["ep01.fr.vtt", "ep02.fr.vtt", "ep03.fr.vtt", "ep04.fr.vtt", "ep06.fr.vtt"]:
    shutil.copy(fx / n, lot / n)
auth = {"basis": "rédigé pour ce dépôt", "ref": "estate/tests/fixture_transcription/batch.json"}
batch = {"batch": "w05-m03-lot-epreuve-reel",
         "items": [{"id": f"ep0{i}", "language": "fr", "subtitles": {"path": f"ep0{i}.fr.vtt", "authorization": auth}} for i in (1, 2, 3, 4)]
         + [{"id": "ep06", "language": "fr", "subtitles": {"path": "ep06.fr.vtt", "authorization": None}}]
         + [{"id": t, "language": "fr", "audio": {"path": f"{t}.wav"}} for t in ("tts01", "tts02")]}
(lot / "batch.json").write_text(json.dumps(batch, ensure_ascii=False, indent=1), encoding="utf-8")

A = json.loads((here / "real_trial.json").read_text(encoding="utf-8"))
B = json.loads((here / "model_b.json").read_text(encoding="utf-8"))
cfg_b = dict(A); cfg_b["entities"] = B["entities"]
if work.exists():
    shutil.rmtree(work)
passes = [txchain.run(lot / "batch.json", cfg, work, label)
          for label, cfg in [("1-reel-A-cache-vide", A), ("2-extracteur-B", cfg_b), ("3-retour-A", A)]]


def words(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c)))


def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return round(d[len(h)] / max(1, len(r)), 4)


hyps = {}
for f in (work / "cache" / "obtain").rglob("*.json"):
    rec = json.loads(f.read_text(encoding="utf-8"))
    if rec.get("model_id") == "whisperx":
        hyps[rec["input_sha256"]] = " ".join(s["text"] for s in rec["output"]["segments"])
asr = {}
for t in ("tts01", "tts02"):
    ref = (lot / f"{t}.ref.txt").read_text(encoding="utf-8-sig").strip()
    hyp = hyps.get(hashlib.sha256((lot / f"{t}.wav").read_bytes()).hexdigest(), "")
    asr[t] = {"reference_chars": len(ref), "wer": wer(ref, hyp) if hyp else None, "hypothesis": hyp}

out = {"mission": "V6-W05-M03", "host": "poste du propriétaire (CPU, sans GPU)", "python": platform.python_version(),
       "prefetch_seconds": prefetch_s,
       "models": {"asr": "whisperx small int8 cpu (faster-whisper)",
                  "entities": "fastino/gliner2-base-v1, licence apache-2.0 (fiche du modèle)"},
       "passes": [{k: v for k, v in s.items() if k not in ("events", "outputs", "manifest")} for s in passes],
       "entities_pass1": {k: v["entities"] for k, v in passes[0]["outputs"].items()},
       "asr_quality": asr,
       "same_output_pass1_pass3": passes[0]["outputs_sha256"] == passes[2]["outputs_sha256"]}
(base / "w05-m03-real-run.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"same": out["same_output_pass1_pass3"], "asr": {k: v["wer"] for k, v in asr.items()}}))
