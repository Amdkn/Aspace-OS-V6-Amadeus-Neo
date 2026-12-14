"""Brief STAP « video-director » : reçu d'une vidéo rendue par le code."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from video_receipt import build, receipt  # noqa: E402

FPS = 10
TIMELINE = {"duration": 3, "beats": [{"at": 0, "name": "ouverture"}, {"at": 1.5, "name": "porte"}, {"at": 3, "name": "fin"}]}
SOURCE = "frame = f(n) : un dégradé qui avance"


def good(n):
    return bytes((n * 7 + i) % 256 for i in range(12))


class VideoReceipt(unittest.TestCase):
    def test_un_bon_rendu_est_verifie_et_reproductible(self):
        a = receipt(producer="antigravity", source_code=SOURCE, frame_fn=good, fps=FPS, timeline=TIMELINE)
        b = receipt(producer="antigravity", source_code=SOURCE, frame_fn=good, fps=FPS, timeline=TIMELINE)
        self.assertEqual(a["status"], "verified")
        self.assertEqual(a["frames"], 30)
        self.assertEqual(a["output_sha256"], b["output_sha256"])
        self.assertEqual(a["source_sha256"], b["source_sha256"])

    def test_sans_controle_ou_sans_image_jamais_verifie(self):
        self.assertEqual(build(producer="x", source_code=SOURCE, timeline=TIMELINE, fps=FPS, frames=[good(0)], checks=[])["status"], "rejected")
        self.assertEqual(build(producer="x", source_code=SOURCE, timeline=TIMELINE, fps=FPS, frames=[], checks=[{"name": "c", "ok": True}])["status"], "rejected")

    def test_un_controle_en_echec_rejette(self):
        blank = lambda n: bytes(12)
        r = receipt(producer="antigravity", source_code=SOURCE, frame_fn=blank, fps=FPS, timeline=TIMELINE)
        self.assertEqual(r["status"], "rejected")
        failed = {c["name"] for c in r["checks"] if not c["ok"]}
        self.assertIn("images_vides", failed)
        self.assertIn("images_figees", failed)

    def test_un_rendu_qui_depend_du_hasard_est_rejete(self):
        rng = random.Random(1)
        noisy = lambda n: bytes(rng.randrange(256) for _ in range(12))
        r = receipt(producer="antigravity", source_code=SOURCE, frame_fn=noisy, fps=FPS, timeline=TIMELINE)
        self.assertEqual(r["status"], "rejected")
        self.assertFalse(next(c for c in r["checks"] if c["name"] == "determinisme")["ok"])

    def test_un_moment_hors_duree_rejette(self):
        late = dict(TIMELINE, beats=TIMELINE["beats"] + [{"at": 4, "name": "trop tard"}])
        r = receipt(producer="antigravity", source_code=SOURCE, frame_fn=good, fps=FPS, timeline=late)
        self.assertEqual(r["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
