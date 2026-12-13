"""W05-M03 : adaptateurs de modèles de la chaîne transcription → normalisation → entités.

Chaque adaptateur déclare son étape, son identifiant de modèle, sa version et sa nature :
- "parser"   : code déterministe qui n'est pas un modèle (lecteur WebVTT, normaliseur) ;
- "stand-in" : remplaçant déterministe et léger, étiqueté comme tel, qui ne prétend pas mesurer le vrai modèle ;
- "real"     : vrai modèle (WhisperX, GLiNER2), chargé seulement si son paquet et ses poids sont présents.

Un adaptateur réel indisponible lève une erreur explicite : la chaîne ne se replie jamais en silence sur un
remplaçant, sinon la preuve dirait « GLiNER » pour un résultat qui n'en vient pas.
Bibliothèque standard seulement ; les paquets des vrais modèles sont importés à la demande.
"""
import html, importlib.util, os, re, struct, tempfile, unicodedata

# ---------------------------------------------------------------------------------------------------------
# Socle commun


class AdapterUnavailable(RuntimeError):
    """Le modèle demandé n'est pas exécutable ici (paquet ou poids absents)."""


class Adapter:
    stage = ""          # "obtain", "normalize" ou "entities"
    model_id = ""
    version = "1"
    kind = "parser"     # "parser", "stand-in" ou "real"
    accepts = ()        # pour l'étape obtain : "subtitles" et/ou "audio"
    passport = None     # pour un candidat STAP : niveau et état de la licence des poids

    def __init__(self, params=None):
        self.params = dict(params or {})

    def available(self):
        return True, "bibliothèque standard"

    def describe(self):
        ok, why = self.available()
        d = {"stage": self.stage, "model_id": self.model_id, "version": self.version, "kind": self.kind,
             "params": self.params, "available": ok, "availability": why}
        if self.passport:
            d["passport"] = self.passport
        return d

    def run(self, payload):  # payload : octets (obtain) ou dict (étapes suivantes)
        raise NotImplementedError


# ---------------------------------------------------------------------------------------------------------
# Étape (a) : obtenir le texte — sous-titres autorisés d'abord, sinon reconnaissance de la parole

TIMING = re.compile(r"^\s*((?:\d+:)?\d{1,2}:\d{2}\.\d{3})\s+-->\s+((?:\d+:)?\d{1,2}:\d{2}\.\d{3})")


def _seconds(stamp):
    parts = [float(p) for p in stamp.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return round(parts[0] * 3600 + parts[1] * 60 + parts[2], 3)


class WebVTTSubtitles(Adapter):
    """Lecteur WebVTT (sous-titres fournis avec une autorisation consignée dans le lot)."""
    stage, model_id, version, kind, accepts = "obtain", "webvtt-parser", "1", "parser", ("subtitles",)

    def run(self, payload):
        text = payload.decode("utf-8-sig")
        blocks = re.split(r"\r?\n\s*\r?\n", text.replace("\r\n", "\n"))
        if not blocks or not blocks[0].lstrip().startswith("WEBVTT"):
            raise ValueError("fichier sans en-tête WEBVTT")
        segments = []
        for block in blocks[1:]:
            lines = [l for l in block.split("\n") if l.strip()]
            if not lines or lines[0].startswith(("NOTE", "STYLE", "REGION")):
                continue
            idx = next((i for i, l in enumerate(lines) if TIMING.match(l)), None)
            if idx is None:
                continue
            start, end = TIMING.match(lines[idx]).groups()
            segments.append({"start": _seconds(start), "end": _seconds(end), "text": "\n".join(lines[idx + 1:])})
        return {"source_kind": "subtitles", "segments": segments,
                "media_seconds": segments[-1]["end"] if segments else 0.0}


def _riff_chunks(data):
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("fichier audio qui n'est pas un WAV RIFF")
    pos = 12
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        yield cid, data[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)


class StandInASRReference(Adapter):
    """REMPLAÇANT de WhisperX : n'écoute pas le son. Il lit la transcription de référence embarquée dans le WAV
    (bloc LIST/INFO, champ ICMT) que l'auteur du lot synthétique y a placée. Sa sortie ne dépend que des octets
    du fichier, ce qui suffit à prouver la propriété de rejeu ; elle ne mesure en rien la qualité d'une ASR."""
    stage, model_id, version, kind, accepts = "obtain", "standin-asr-embedded-reference", "1", "stand-in", ("audio",)

    def run(self, payload):
        fmt = comment = None
        frames = 0
        for cid, body in _riff_chunks(payload):
            if cid == b"fmt ":
                fmt = struct.unpack("<HHIIHH", body[:16])
            elif cid == b"data":
                frames = len(body)
            elif cid == b"LIST" and body[:4] == b"INFO":
                for sub, sbody in _riff_chunks(b"RIFF\0\0\0\0WAVE" + body[4:]):
                    if sub == b"ICMT":
                        comment = sbody.rstrip(b"\0").decode("utf-8")
        if fmt is None or comment is None:
            raise ValueError("WAV sans format ou sans transcription de référence embarquée")
        seconds = round(frames / fmt[3], 3) if fmt[3] else 0.0
        lines = [l for l in comment.split("\n") if l.strip()]
        step = seconds / max(len(lines), 1)
        segments = [{"start": round(i * step, 3), "end": round((i + 1) * step, 3), "text": l} for i, l in enumerate(lines)]
        return {"source_kind": "asr", "segments": segments, "media_seconds": seconds}


class WhisperXASR(Adapter):
    """Vrai modèle : WhisperX (faster-whisper + VAD) sur CPU. Paramètres attendus : whisper_arch, compute_type,
    language, batch_size. Chargé une seule fois par processus ; jamais exécuté sans paquet ni poids locaux."""
    stage, model_id, version, kind, accepts = "obtain", "whisperx", "1", "real", ("audio",)
    _model = None

    def available(self):
        if importlib.util.find_spec("whisperx") is None:
            return False, "paquet whisperx absent de l'environnement"
        return True, "paquet whisperx présent"

    def run(self, payload):
        ok, why = self.available()
        if not ok:
            raise AdapterUnavailable(why)
        import whisperx  # importé à la demande : la chaîne reste en bibliothèque standard sans lui
        p = self.params
        if self._model is None:
            self._model = whisperx.load_model(p.get("whisper_arch", "small"), p.get("device", "cpu"),
                                              compute_type=p.get("compute_type", "int8"),
                                              language=p.get("language"), local_files_only=True)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(payload)
            path = f.name
        try:
            audio = whisperx.load_audio(path)
            result = self._model.transcribe(audio, batch_size=int(p.get("batch_size", 4)))
        finally:
            os.unlink(path)
        segments = [{"start": round(float(s["start"]), 3), "end": round(float(s["end"]), 3), "text": s["text"].strip()}
                    for s in result["segments"]]
        return {"source_kind": "asr", "segments": segments, "media_seconds": round(len(audio) / 16000, 3),
                "language": result.get("language")}


# ---------------------------------------------------------------------------------------------------------
# Étape (b) : normaliser et segmenter en phrases

TAG = re.compile(r"<[^>]+>")
END = re.compile(r"[.!?…]['»\")]*$")


class Normalizer(Adapter):
    """Retire les balises WebVTT, décode les entités HTML, passe en NFC, replie les espaces, puis fusionne
    les répliques jusqu'à une ponctuation finale. Les décalages des phrases portent sur le texte normalisé."""
    stage, model_id, version, kind = "normalize", "nfc-sentence-merge", "1", "parser"

    def run(self, payload):
        sentences, buf, start = [], [], None
        for seg in payload["segments"]:
            t = unicodedata.normalize("NFC", html.unescape(TAG.sub("", seg["text"])))
            t = re.sub(r"\s+", " ", t).strip()
            if not t:
                continue
            if start is None:
                start = seg["start"]
            buf.append(t)
            if END.search(t):
                sentences.append({"start": start, "end": seg["end"], "text": " ".join(buf)})
                buf, start = [], None
        if buf:
            sentences.append({"start": start, "end": payload["segments"][-1]["end"], "text": " ".join(buf)})
        text, offset = [], 0
        for i, s in enumerate(sentences):
            s["i"], s["offset"] = i, offset
            text.append(s["text"])
            offset += len(s["text"]) + 1
        joined = "\n".join(text)
        return {"source_kind": payload["source_kind"], "sentences": sentences, "text": joined, "chars": len(joined)}


# ---------------------------------------------------------------------------------------------------------
# Étape (c) : extraction d'entités

DATE = re.compile(r"\b(?:\d{1,2}(?:er)?\s+(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|"
                  r"novembre|décembre)\s+\d{4}|\d{4}-\d{2}-\d{2})\b", re.IGNORECASE)
CAP = r"[A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ][\w’'\-.]*"
CAPRUN = re.compile(rf"{CAP}(?:\s+(?:(?:de|du|des|d’|d'|la|le)\s+)?{CAP})*")
FUNCTION_WORDS = set("""Le La Les L’ L' Un Une Des Du De Ce Cet Cette Ces Il Elle Ils Elles On Nous Vous Je Tu
Et Mais Ou Donc Or Ni Car Puis Ensuite Enfin Alors Ici Là Dans En Pour Avec Sans Sur Sous Chez Par Pendant
Bonjour Merci Aujourd’hui Aujourd'hui Demain Hier Chaque Tout Toute Tous Toutes Quand Si Comme Après Avant
Voici Voilà Oui Non Notre Votre Leur""".split())


def _entity(text, label, start, sentence):
    return {"text": text, "label": label, "start": start, "end": start + len(text), "sentence": sentence}


def _finish(entities):
    entities.sort(key=lambda e: (e["start"], e["end"], e["label"]))
    labels = {}
    for e in entities:
        labels[e["label"]] = labels.get(e["label"], 0) + 1
    return {"entities": entities, "count": len(entities), "labels": dict(sorted(labels.items()))}


class StandInNERCapitalized(Adapter):
    """REMPLAÇANT « modèle A » : repère les suites de mots à majuscule (hors mot-outil en tête de phrase) sous
    une étiquette non typée, et les dates sous l'étiquette « date ». Grossier à dessein."""
    stage, model_id, version, kind = "entities", "standin-ner-capitalized", "1", "stand-in"

    def run(self, payload):
        out = []
        for s in payload["sentences"]:
            taken = []
            for m in DATE.finditer(s["text"]):
                out.append(_entity(m.group(0), "date", s["offset"] + m.start(), s["i"]))
                taken.append(m.span())
            for m in CAPRUN.finditer(s["text"]):
                words = m.group(0).split()
                lead = 0
                while lead < len(words) and words[lead] in FUNCTION_WORDS:
                    lead += 1
                if lead == len(words) or any(a <= m.start() < b for a, b in taken):
                    continue
                span = " ".join(words[lead:]).rstrip(".")
                pos = m.start() + m.group(0).find(words[lead])
                out.append(_entity(span, "entité", s["offset"] + pos, s["i"]))
        return _finish(out)


class StandInNERGazetteer(Adapter):
    """REMPLAÇANT « modèle B » : dictionnaire typé fourni en paramètre (étiquette → formes) et dates. Le
    dictionnaire fait partie des paramètres, donc de la clé de cache : le modifier refait cette étape seule."""
    stage, model_id, version, kind = "entities", "standin-ner-gazetteer", "1", "stand-in"

    def run(self, payload):
        gaz = self.params.get("gazetteer", {})
        forms = sorted(((f, lab) for lab, fs in gaz.items() for f in fs), key=lambda x: -len(x[0]))
        out = []
        for s in payload["sentences"]:
            taken = []
            for m in DATE.finditer(s["text"]):
                out.append(_entity(m.group(0), "date", s["offset"] + m.start(), s["i"]))
                taken.append(m.span())
            for form, label in forms:
                for m in re.finditer(rf"(?<![\w]){re.escape(form)}(?![\w])", s["text"]):
                    if any(a < m.end() and m.start() < b for a, b in taken):
                        continue
                    taken.append(m.span())
                    out.append(_entity(form, label, s["offset"] + m.start(), s["i"]))
        return _finish(out)


class GLiNER2Extractor(Adapter):
    """Vrai modèle : GLiNER2 (candidat STAP « gliner », niveau L0). La licence de ses poids n'est PAS confirmée
    (passeport W06-M01 : code_license null, relation derived_from au niveau hypothèse) : l'adaptateur refuse de
    tourner sans `trial_only: true` dans ses paramètres, qui le cantonne aux lots d'épreuve synthétiques."""
    stage, model_id, version, kind = "entities", "gliner2", "1", "real"
    passport = {"candidate": "gliner", "level": "L0 (hypothèse)", "weights_licence": "non confirmée",
                "source": "estate/stap/candidates_w06.json"}
    _model = None

    def available(self):
        if importlib.util.find_spec("gliner2") is None:
            return False, "paquet gliner2 absent de l'environnement"
        return True, "paquet gliner2 présent"

    def run(self, payload):
        if not self.params.get("trial_only"):  # garde de licence vérifiée avant toute autre condition
            raise AdapterUnavailable("licence des poids GLiNER non confirmée : épreuve seulement (trial_only)")
        ok, why = self.available()
        if not ok:
            raise AdapterUnavailable(why)
        from gliner2 import GLiNER2  # importé à la demande
        if self._model is None:
            self._model = GLiNER2.from_pretrained(self.params.get("checkpoint", "fastino/gliner2-base-v1"))
        labels, threshold = self.params.get("labels", []), float(self.params.get("threshold", 0.5))
        out = []
        for s in payload["sentences"]:
            res = self._model.extract_entities(s["text"], labels, include_confidence=True, include_spans=True)
            for label, items in res.get("entities", {}).items():
                for it in items:
                    if it.get("confidence", 1.0) >= threshold:
                        e = _entity(it["text"], label, s["offset"] + int(it["start"]), s["i"])
                        e["confidence"] = round(float(it["confidence"]), 4)
                        out.append(e)
        return _finish(out)


REGISTRY = {cls.model_id: cls for cls in (WebVTTSubtitles, StandInASRReference, WhisperXASR, Normalizer,
                                          StandInNERCapitalized, StandInNERGazetteer, GLiNER2Extractor)}


def build(spec):
    """spec = {"model": identifiant, "version": "1", "params": {...}} → adaptateur. La version demandée doit
    être celle du code : une version périmée dans une configuration est une erreur, pas un cache faux."""
    cls = REGISTRY[spec["model"]]
    if spec.get("version", cls.version) != cls.version:
        raise ValueError(f"{spec['model']} : version {spec['version']} demandée, {cls.version} disponible")
    return cls(spec.get("params"))
