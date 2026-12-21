"""Tests de la capacité amadeus.shf.workspace_drift_radar (GM-SHF-CAP-001).

Vrais dépôts Git et remotes bare ; seule la santé AMF est injectée pour rester déterministe.
    python shf/tests/test_workspace_drift_radar.py -v
"""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from shf.capabilities import workspace_drift_radar as radar  # noqa: E402

TARGET = "release/genesis-shf-001"


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()


def healthy_probe():
    return {
        "captured_at_ms": int(time.time() * 1000),
        "backends": {
            "filesystem": {"aggregate": "ONLINE", "capabilities": {"machine.fs.read": "AVAILABLE"}},
            "process": {"aggregate": "ONLINE", "capabilities": {}},
            "browser": {"aggregate": "ONLINE", "capabilities": {}},
        },
        "browser_available": True,
        "software_available": True,
    }


class WorkspaceDriftRadar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.bare = base / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.wt = base / "wt"
        subprocess.run(["git", "init", "-q", "-b", "work", str(self.wt)], check=True)
        git(self.wt, "config", "user.name", "t")
        git(self.wt, "config", "user.email", "t@example.invalid")
        git(self.wt, "remote", "add", "origin", str(self.bare))
        (self.wt / "a.txt").write_text("a\n", encoding="utf-8")
        git(self.wt, "add", "a.txt")
        git(self.wt, "commit", "-q", "-m", "a")
        git(self.wt, "push", "-q", "origin", f"HEAD:refs/heads/{TARGET}")
        git(self.wt, "push", "-q", "-u", "origin", "work")

    def tearDown(self):
        self.tmp.cleanup()

    def run_scan(self, **kw):
        return radar.scan({"demo": self.wt}, target=TARGET, amf_probe=healthy_probe, **kw)

    def test_aligned_workspace_reports_no_drift(self):
        r = self.run_scan()
        self.assertEqual(r["verdict"], "ALIGNED")
        self.assertEqual(r["repos"][0]["status"], "ALIGNED")
        self.assertFalse(r["blocking_drift"])

    def test_uncommitted_and_unpushed_work_is_blocking_drift(self):
        (self.wt / "b.txt").write_text("b\n", encoding="utf-8")
        r = self.run_scan()
        self.assertIn("demo:UNCOMMITTED_CHANGES", r["drift"])
        git(self.wt, "add", "b.txt")
        git(self.wt, "commit", "-q", "-m", "b")
        r = self.run_scan()
        self.assertIn("demo:UNPUSHED_COMMITS", r["drift"])
        self.assertIn("demo:NOT_INTEGRATED_IN_TARGET", r["drift"])
        self.assertTrue(r["blocking_drift"])
        self.assertEqual(r["verdict"], "BLOCKING_DRIFT")

    def test_pushed_but_not_integrated_is_non_blocking_drift(self):
        (self.wt / "c.txt").write_text("c\n", encoding="utf-8")
        git(self.wt, "add", "c.txt")
        git(self.wt, "commit", "-q", "-m", "c")
        git(self.wt, "push", "-q", "origin", "work")
        r = self.run_scan()
        self.assertEqual(r["drift"], ["demo:NOT_INTEGRATED_IN_TARGET"])
        self.assertEqual(r["verdict"], "DRIFT")

    def test_missing_worktree_and_absent_target(self):
        r = radar.scan({"ghost": Path(self.tmp.name) / "nope"}, target=TARGET, amf_probe=healthy_probe)
        self.assertTrue(r["blocking_drift"])
        r = radar.scan({"demo": self.wt}, target="release/does-not-exist", amf_probe=healthy_probe)
        self.assertIn("demo:TARGET_BRANCH_ABSENT", r["drift"])

    def test_amf_offline_or_stale_health_is_detected(self):
        def offline():
            snap = healthy_probe()
            snap["backends"]["browser"]["aggregate"] = "UNAVAILABLE"
            return snap

        def stale():
            snap = healthy_probe()
            snap["captured_at_ms"] -= 60_000
            return snap

        r = radar.scan({"demo": self.wt}, target=TARGET, amf_probe=offline)
        self.assertIn("amf:AMF_BACKEND_OFFLINE", r["drift"])
        self.assertTrue(r["blocking_drift"])
        r = radar.scan({"demo": self.wt}, target=TARGET, amf_probe=stale)
        self.assertIn("amf:AMF_HEALTH_STALE", r["drift"])

    def test_fingerprint_is_deterministic(self):
        a = self.run_scan()
        b = self.run_scan()
        self.assertEqual(a["fingerprint_sha256"], b["fingerprint_sha256"])
        self.assertEqual(len(a["fingerprint_sha256"]), 64)

    def test_cli_invocation_from_independent_process(self):
        proc = subprocess.run(
            [sys.executable, "-m", "shf.capabilities.workspace_drift_radar", "--manifest", "",
             "--repo", f"demo={self.wt}", "--target", TARGET, "--no-amf"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["ok"])
        self.assertEqual(out["capability"], radar.CAPABILITY_ID)
        self.assertEqual(out["schema"], radar.SCHEMA)


if __name__ == "__main__":
    unittest.main()
