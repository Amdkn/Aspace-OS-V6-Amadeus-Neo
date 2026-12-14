"""Brief STAP « BlenderWorld » : évaluateur rendu contre référence et règle de révision."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blender_loop import ScoreError, accept_revision, fused_score, pixel_similarity  # noqa: E402


def ppm(path, w, h, fill):
    with open(path, "wb") as f:
        f.write(b"P6\n# test\n%d %d\n255\n" % (w, h))
        f.write(bytes(fill(x, y)[c] for y in range(h) for x in range(w) for c in range(3)))


class BlenderLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.ref = os.path.join(d, "ref.ppm")
        self.same = os.path.join(d, "same.ppm")
        self.near = os.path.join(d, "near.ppm")
        self.far = os.path.join(d, "far.ppm")
        grad = lambda x, y: (x * 30 % 256, y * 30 % 256, 128)
        ppm(self.ref, 8, 8, grad)
        ppm(self.same, 8, 8, grad)
        ppm(self.near, 8, 8, lambda x, y: (x * 30 % 256, y * 30 % 256, 140))
        ppm(self.far, 8, 8, lambda x, y: (255, 0, 0))

    def tearDown(self):
        self.tmp.cleanup()

    def test_l_image_identique_a_le_meilleur_score(self):
        same = pixel_similarity(self.same, self.ref)
        near = pixel_similarity(self.near, self.ref)
        far = pixel_similarity(self.far, self.ref)
        self.assertEqual(same, 1.0)
        self.assertGreater(same, near)
        self.assertGreater(near, far)

    def test_une_revision_moins_bonne_est_refusee(self):
        near = pixel_similarity(self.near, self.ref)
        far = pixel_similarity(self.far, self.ref)
        self.assertFalse(accept_revision(near, far))
        self.assertTrue(accept_revision(far, near))
        self.assertFalse(accept_revision(near, near))
        self.assertTrue(accept_revision(None, far))
        self.assertFalse(accept_revision(near, None))

    def test_tailles_differentes_refusees(self):
        small = os.path.join(self.tmp.name, "small.ppm")
        ppm(small, 4, 4, lambda x, y: (0, 0, 0))
        with self.assertRaises(ScoreError):
            pixel_similarity(small, self.ref)

    def test_score_fusionne_et_notation_incomplete(self):
        rubrics = [{"id": "silhouette", "weight": 2}, {"id": "arc", "weight": 1}]
        s = fused_score(rubrics, [{"id": "silhouette", "score": 1}, {"id": "arc", "score": 0}],
                        [{"id": "lumiere", "score": 8}, {"id": "matiere", "score": 6}])
        self.assertAlmostEqual(s, 0.5 * (100 * 2 / 3 + 70), places=5)
        with self.assertRaises(ScoreError):
            fused_score(rubrics, [{"id": "silhouette", "score": 1}], [{"id": "lumiere", "score": 8}])
        with self.assertRaises(ScoreError):
            fused_score(rubrics, [{"id": "silhouette", "score": 1}, {"id": "arc", "score": 2}], [{"id": "l", "score": 8}])
        with self.assertRaises(ScoreError):
            fused_score(rubrics, [{"id": "silhouette", "score": 1}, {"id": "arc", "score": 1}], [{"id": "l", "score": 11}])


if __name__ == "__main__":
    unittest.main()
