"""Brief STAP « video-director » (ADR 0031, chaînes 4 et 5, P01 reçu commun, P02 vérifié sur contrôles rejoués).

Concept relevé dans video-director (MIT, révision 4747e5c) et réécrit, rien n'est copié :
- une vidéo est du code : chaque image est une fonction pure du numéro d'image ;
- une seule ligne de temps nomme chaque moment en secondes, et tout la lit ;
- l'agent ne regarde pas la vidéo, il la mesure : durée, images vides, images figées, déterminisme.

Le reçu porte le producteur, l'empreinte du code et du résultat, et les contrôles rejoués.
« verified » exige au moins un contrôle et tous réussis ; un rendu vide n'est jamais un succès.
Bibliothèque standard seulement. Les images sont des octets bruts (une image = un bloc de pixels).
"""
import hashlib
import json


def _h(data):
    return hashlib.sha256(data).hexdigest()


def render(frame_fn, fps, seconds):
    """Rend la vidéo : frame_fn(n) -> octets, appelée pour chaque image, dans n'importe quel ordre."""
    count = round(fps * seconds)
    return [frame_fn(n) for n in range(count)]


def check_duration(frames, fps, timeline):
    end = max(b["at"] for b in timeline["beats"]) if timeline["beats"] else 0
    want = timeline["duration"]
    got = len(frames) / fps
    ok = abs(got - want) <= 1 / fps and end <= want
    return {"name": "duree", "ok": ok, "detail": f"{got:.3f}s pour {want}s, dernier moment à {end}s"}


def check_no_blank(frames):
    blank = [i for i, f in enumerate(frames) if not f or len(set(f)) == 1]
    return {"name": "images_vides", "ok": not blank, "detail": f"{len(blank)} image(s) unie(s)"}


def check_no_freeze(frames, fps, max_still_seconds):
    longest = run = 1
    for a, b in zip(frames, frames[1:]):
        run = run + 1 if a == b else 1
        longest = max(longest, run)
    ok = longest / fps <= max_still_seconds
    return {"name": "images_figees", "ok": ok, "detail": f"plus long arrêt {longest / fps:.2f}s"}


def check_deterministic(frame_fn, fps, seconds, frames):
    again = render(frame_fn, fps, seconds)
    backwards = [frame_fn(n) for n in reversed(range(len(frames)))][::-1]
    ok = again == frames == backwards
    return {"name": "determinisme", "ok": ok, "detail": "même rendu, dans l'ordre et à rebours"}


def receipt(*, producer, source_code, frame_fn, fps, timeline, max_still_seconds=2.0):
    frames = render(frame_fn, fps, timeline["duration"])
    checks = [
        check_duration(frames, fps, timeline),
        check_no_blank(frames),
        check_no_freeze(frames, fps, max_still_seconds),
        check_deterministic(frame_fn, fps, timeline["duration"], frames),
    ]
    return build(producer=producer, source_code=source_code, timeline=timeline, fps=fps,
                 frames=frames, checks=checks)


def build(*, producer, source_code, timeline, fps, frames, checks):
    output = hashlib.sha256()
    for f in frames:
        output.update(_h(f).encode())
    verified = bool(checks) and bool(frames) and all(c["ok"] for c in checks)
    return {
        "kind": "video_render",
        "produced_by": producer,
        "source_sha256": _h(source_code.encode()),
        "timeline_sha256": _h(json.dumps(timeline, sort_keys=True, separators=(",", ":")).encode()),
        "fps": fps,
        "frames": len(frames),
        "output_sha256": output.hexdigest(),
        "checks": checks,
        "status": "verified" if verified else "rejected",
    }
