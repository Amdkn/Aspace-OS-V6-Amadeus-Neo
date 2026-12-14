"""Brief STAP « agent-office » : postes d'agents persistants et cloisonnés.
Exécution : python3 -I -m unittest discover -s orchestration/tests -p 'test_workstation.py'
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from workstation import StationError, Workstations  # noqa: E402


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class WorkstationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        origin = os.path.join(root, "origin.git")
        git(root, "init", "-q", "--bare", "-b", "main", origin)
        self.repo = os.path.join(root, "projet")
        git(root, "clone", "-q", origin, self.repo)
        git(self.repo, "checkout", "-q", "-b", "main")
        open(os.path.join(self.repo, "a.txt"), "w").write("a")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "a")
        git(self.repo, "push", "-q", "-u", "origin", "main")
        # Un second clone pousse une fusion que le projet n'a pas encore tirée.
        other = os.path.join(root, "github")
        git(root, "clone", "-q", origin, other)
        open(os.path.join(other, "b.txt"), "w").write("b")
        git(other, "add", ".")
        git(other, "commit", "-qm", "b")
        git(other, "push", "-q", "origin", "main")
        self.merged = git(other, "rev-parse", "HEAD")
        self.home = os.path.join(root, "postes")

    def tearDown(self):
        self.tmp.cleanup()

    def test_un_poste_part_de_la_derniere_fusion_d_origine(self):
        ws = Workstations(self.repo, self.home)
        s = ws.create("antigravity-1", "google")
        self.assertEqual(s["base"], self.merged)
        self.assertTrue(os.path.exists(os.path.join(s["worktree"], "b.txt")))
        self.assertEqual(git(s["worktree"], "rev-parse", "--abbrev-ref", "HEAD"), "agent/antigravity-1")

    def test_deux_postes_et_aucun_acces_croise(self):
        ws = Workstations(self.repo, self.home)
        a = ws.create("antigravity-1", "google")
        b = ws.create("chatgpt-1", "openai")
        self.assertTrue(ws.check_access("antigravity-1", os.path.join(a["worktree"], "x.py")))
        self.assertTrue(ws.check_access("chatgpt-1", b["memory"]))
        with self.assertRaises(StationError):
            ws.check_access("antigravity-1", os.path.join(b["worktree"], "x.py"))
        with self.assertRaises(StationError):
            ws.check_access("chatgpt-1", self.repo)
        with self.assertRaises(StationError):
            ws.check_access("inconnu", a["worktree"])

    def test_le_poste_survit_au_redemarrage(self):
        Workstations(self.repo, self.home).create("antigravity-1", "google")
        again = Workstations(self.repo, self.home)
        s = again.get("antigravity-1")
        self.assertEqual(s["provider"], "google")
        self.assertIs(again.create("antigravity-1", "google"), again.get("antigravity-1"))

    def test_identifiant_et_fournisseur_obligatoires(self):
        ws = Workstations(self.repo, self.home)
        with self.assertRaises(StationError):
            ws.create("../evasion", "google")
        with self.assertRaises(StationError):
            ws.create("claude-1", "")


if __name__ == "__main__":
    unittest.main()
