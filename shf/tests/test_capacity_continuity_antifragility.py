"""10 antifragility counter-proofs for the Source Control & Capacity Continuity Engine (ADR 0035).

Real git repositories, real bare remotes, real OS subprocesses (brutal os._exit(70)),
and a local HTTP server speaking the GitHub REST Issues/Pulls subset. No success is simulated.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

V6 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V6))

from shf.capacity_continuity import (  # noqa: E402
    GitHubRestAdapter,
    SourceControlCapacityEngine,
    UnauthorizedPromotionError,
)
from shf.continuity import FencingTokenRejectedError  # noqa: E402

GIT_ID = ["-c", "user.name=shf-test", "-c", "user.email=shf-test@example.invalid"]
REPO = "Amdkn/shf-test"
TARGET = "release/test"


def g(cwd, *args, check=True):
    p = subprocess.run(["git", *GIT_ID, *args], cwd=str(cwd), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr}")
    return p.stdout.strip()


def make_remote(tmp: Path) -> Path:
    bare = tmp / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    seed = tmp / "seed"
    subprocess.run(["git", "clone", str(bare), str(seed)], check=True, capture_output=True)
    (seed / "README.md").write_text("seed\n", encoding="utf-8")
    (seed / "state.txt").write_text("OK\n", encoding="utf-8")
    (seed / "check.py").write_text(
        "import pathlib,sys\nsys.exit(1 if 'BROKEN' in pathlib.Path('state.txt').read_text() else 0)\n",
        encoding="utf-8",
    )
    g(seed, "add", "-A")
    g(seed, "commit", "-m", "seed")
    g(seed, "push", "origin", "main")
    g(seed, "checkout", "-b", TARGET)
    g(seed, "push", "-u", "origin", TARGET)
    return bare


def clone(bare: Path, dest: Path) -> Path:
    subprocess.run(["git", "clone", str(bare), str(dest)], check=True, capture_output=True)
    g(dest, "checkout", TARGET)
    return dest


def remote_sha(bare: Path, branch: str) -> str:
    out = subprocess.run(["git", "ls-remote", str(bare), f"refs/heads/{branch}"], capture_output=True, text=True).stdout
    return out.split()[0] if out.strip() else ""


class FakeGitHub:
    """Local HTTP server implementing the GitHub REST Issues/Pulls subset used by the engine."""

    def __init__(self):
        self.issues = []
        self.pulls = []
        self.lock = threading.Lock()
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                with fake.lock:
                    if u.path.endswith("/issues"):
                        return self._send(200, list(fake.issues))
                    if u.path.endswith("/pulls"):
                        head = (q.get("head") or [""])[0].split(":")[-1]
                        base = (q.get("base") or [""])[0]
                        res = [p for p in fake.pulls if p["state"] == "open" and (not head or p["head"]["ref"] == head) and (not base or p["base"]["ref"] == base)]
                        return self._send(200, res)
                self._send(404, {"message": "not found"})

            def do_POST(self):
                u = urlparse(self.path)
                b = self._body()
                with fake.lock:
                    if u.path.endswith("/issues"):
                        n = len(fake.issues) + len(fake.pulls) + 1
                        it = {"number": n, "title": b["title"], "body": b.get("body", ""), "html_url": f"http://fake/issues/{n}"}
                        fake.issues.append(it)
                        return self._send(201, it)
                    if u.path.endswith("/pulls"):
                        n = len(fake.issues) + len(fake.pulls) + 1
                        pr = {"number": n, "title": b["title"], "body": b.get("body", ""), "state": "open",
                              "head": {"ref": b["head"]}, "base": {"ref": b["base"]}, "html_url": f"http://fake/pull/{n}"}
                        fake.pulls.append(pr)
                        return self._send(201, pr)
                self._send(404, {"message": "not found"})

            def do_PATCH(self):
                u = urlparse(self.path)
                b = self._body()
                n = int(u.path.rstrip("/").split("/")[-1])
                with fake.lock:
                    for p in fake.pulls:
                        if p["number"] == n:
                            p.update({k: v for k, v in b.items() if k in ("title", "body")})
                            p["updates"] = p.get("updates", 0) + 1
                            return self._send(200, p)
                self._send(404, {"message": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def adapter(self):
        return GitHubRestAdapter(api_base_url=self.url, use_gh_cli_when_no_token=False, timeout_s=5)

    def close(self):
        self.server.shutdown()


def run_child(code: str, timeout=60) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(V6) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, env=env, timeout=timeout, cwd=str(V6))


class CapacityContinuityAntifragility(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="shf_cc_", ignore_cleanup_errors=True)
        self.tmp = Path(self._td.name)
        self.bare = make_remote(self.tmp)
        self.db = self.tmp / "wg.sqlite3"
        self.gh = FakeGitHub()

    def tearDown(self):
        self.gh.close()
        self._td.cleanup()

    def _engine(self):
        return SourceControlCapacityEngine(self.db)

    def _prepare(self, eng, mission, wt, branch, fname, content):
        eng.materialize_intent(f"INT-{mission}", "ADR-0035", mission, f"Mission {mission}", REPO, integration_target=TARGET)
        eng.ensure_issue_and_branch(mission, wt, branch, base_ref=TARGET, create_remote_issue=False)
        (Path(wt) / fname).write_text(content, encoding="utf-8")
        return eng.record_changeset(mission, wt, worker_id=f"w-{mission}", files=[fname], summary=f"{mission} change")

    def test_01_brutal_kill_after_commit_preserves_work(self):
        wt = clone(self.bare, self.tmp / "wt1")
        r = run_child(f"""
            import os
            from shf.capacity_continuity import SourceControlCapacityEngine
            eng = SourceControlCapacityEngine(r'{self.db}')
            eng.materialize_intent('INT-M1','ADR-0035','M1','m1','{REPO}', integration_target='{TARGET}')
            eng.ensure_issue_and_branch('M1', r'{wt}', 'feat/m1', base_ref='{TARGET}', create_remote_issue=False)
            open(r'{wt}/a.txt','w').write('A\\n')
            cs = eng.record_changeset('M1', r'{wt}', worker_id='w1', files=['a.txt'], summary='m1', changeset_id='cs-m1')
            eng.commit_and_publish('cs-m1', 'feat: m1', worker_id='w1', push=False)
            os._exit(70)
        """)
        self.assertEqual(r.returncode, 70, r.stderr)
        eng = self._engine()
        cs = eng.get_changeset("cs-m1")
        self.assertEqual(cs["save_state"], "LOCAL_SAVED")
        self.assertEqual(g(wt, "rev-parse", "feat/m1"), cs["commit_sha"])
        self.assertIn("a.txt", g(wt, "show", "--name-only", cs["commit_sha"]))
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("pragma integrity_check").fetchone()[0], "ok")

    def test_02_restart_between_commit_and_push_resumes_deterministically(self):
        wt = clone(self.bare, self.tmp / "wt2")
        r = run_child(f"""
            import os
            from shf.capacity_continuity import SourceControlCapacityEngine
            eng = SourceControlCapacityEngine(r'{self.db}')
            eng.materialize_intent('INT-M2','ADR-0035','M2','m2','{REPO}', integration_target='{TARGET}')
            eng.ensure_issue_and_branch('M2', r'{wt}', 'feat/m2', base_ref='{TARGET}', create_remote_issue=False)
            open(r'{wt}/b.txt','w').write('B\\n')
            eng.record_changeset('M2', r'{wt}', worker_id='w2', files=['b.txt'], summary='m2', changeset_id='cs-m2')
            eng.commit_and_publish('cs-m2', 'feat: m2', worker_id='w2', push=False)
            os._exit(70)
        """)
        self.assertEqual(r.returncode, 70, r.stderr)
        self.assertEqual(remote_sha(self.bare, "feat/m2"), "")
        eng = self._engine()
        before = eng.get_changeset("cs-m2")["commit_sha"]
        count_before = g(wt, "rev-list", "--count", "feat/m2")
        res = eng.reconcile_state()
        cs = eng.get_changeset("cs-m2")
        self.assertEqual(cs["save_state"], "REMOTE_VERIFIED", res)
        self.assertEqual(cs["commit_sha"], before)
        self.assertEqual(remote_sha(self.bare, "feat/m2"), before)
        self.assertEqual(g(wt, "rev-list", "--count", "feat/m2"), count_before)
        self.assertEqual(eng.reconcile_state()["reconciled_count"], 0)

    def test_03_push_succeeded_crash_before_pr_reconciles_without_duplicate(self):
        wt = clone(self.bare, self.tmp / "wt3")
        r = run_child(f"""
            import os
            from shf.capacity_continuity import SourceControlCapacityEngine, GitHubRestAdapter
            eng = SourceControlCapacityEngine(r'{self.db}')
            eng.materialize_intent('INT-M3','ADR-0035','M3','m3','{REPO}', integration_target='{TARGET}')
            eng.ensure_issue_and_branch('M3', r'{wt}', 'feat/m3', base_ref='{TARGET}', create_remote_issue=False)
            open(r'{wt}/c.txt','w').write('C\\n')
            eng.record_changeset('M3', r'{wt}', worker_id='w3', files=['c.txt'], summary='m3', changeset_id='cs-m3')
            eng.commit_and_publish('cs-m3', 'feat: m3', worker_id='w3', push=True)
            # PR created on GitHub, then crash BEFORE it is recorded in WorkGraph
            GitHubRestAdapter(api_base_url='{self.gh.url}', use_gh_cli_when_no_token=False).create_pr('{REPO}', 't', 'feat/m3', '{TARGET}', 'b')
            os._exit(70)
        """)
        self.assertEqual(r.returncode, 70, r.stderr)
        eng = self._engine()
        self.assertIsNone(eng.get_changeset("cs-m3")["pr_number"])
        res = eng.reconcile_state(gh_adapter=self.gh.adapter())
        self.assertEqual(len(self.gh.pulls), 1, res)
        cs = eng.get_changeset("cs-m3")
        self.assertEqual(cs["pr_number"], self.gh.pulls[0]["number"])
        again = eng.ensure_or_update_pr("cs-m3", TARGET, gh_adapter=self.gh.adapter())
        self.assertEqual(again["status"], "UPDATED")
        self.assertEqual(len(self.gh.pulls), 1)

    def test_04_two_concurrent_agents_cannot_overwrite_or_lose_changesets(self):
        wta = clone(self.bare, self.tmp / "wta")
        wtb = clone(self.bare, self.tmp / "wtb")
        code = """
            from shf.capacity_continuity import SourceControlCapacityEngine
            eng = SourceControlCapacityEngine(r'{db}')
            eng.materialize_intent('INT-{m}','ADR-0035','{m}','{m}','{repo}', integration_target='{t}')
            eng.ensure_issue_and_branch('{m}', r'{wt}', 'feat/{m}', base_ref='{t}', create_remote_issue=False)
            open(r'{wt}/{m}.txt','w').write('{m}\\n')
            eng.record_changeset('{m}', r'{wt}', worker_id='w-{m}', files=['{m}.txt'], summary='{m}', changeset_id='cs-{m}')
            print(eng.commit_and_publish('cs-{m}', 'feat: {m}', worker_id='w-{m}', push=True)['save_state'])
        """
        env = os.environ.copy()
        env["PYTHONPATH"] = str(V6)
        procs = [
            subprocess.Popen([sys.executable, "-c", textwrap.dedent(code.format(db=self.db, m=m, repo=REPO, t=TARGET, wt=wt))],
                             cwd=str(V6), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for m, wt in (("ma", wta), ("mb", wtb))
        ]
        outs = [p.communicate(timeout=90) for p in procs]
        for p, (o, e) in zip(procs, outs):
            self.assertEqual(p.returncode, 0, e)
            self.assertIn("REMOTE_VERIFIED", o)
        eng = self._engine()
        # Writer lease contention on the same resource is fenced.
        eng.continuity.acquire_lease("git:shared:feat/x", "worker-a", "ma", ttl_s=60)
        with self.assertRaises(FencingTokenRejectedError):
            eng.continuity.acquire_lease("git:shared:feat/x", "worker-b", "mb", ttl_s=60)
        eng.integrate_changeset("cs-ma", TARGET)
        res_b = eng.integrate_changeset("cs-mb", TARGET)
        self.assertTrue(res_b["target_moved_reconciled"])
        check = clone(self.bare, self.tmp / "check4")
        self.assertTrue((check / "ma.txt").is_file())
        self.assertTrue((check / "mb.txt").is_file())

    def test_05_concurrent_merge_target_modification_detected_and_reconciled(self):
        wt = clone(self.bare, self.tmp / "wt5")
        eng = self._engine()
        cs = self._prepare(eng, "M5", wt, "feat/m5", "e.txt", "E\n")
        eng.commit_and_publish(cs["changeset_id"], "feat: m5", worker_id="w-M5")
        other = clone(self.bare, self.tmp / "other5")
        (other / "concurrent.txt").write_text("X\n", encoding="utf-8")
        g(other, "add", "concurrent.txt")
        g(other, "commit", "-m", "concurrent target move")
        g(other, "push", "origin", TARGET)
        el = eng.evaluate_merge_eligibility(cs["changeset_id"], TARGET)
        self.assertTrue(el["target_moved"])
        self.assertTrue(el["clean_reconcilable"])
        self.assertTrue(el["eligible"], el)
        res = eng.integrate_changeset(cs["changeset_id"], TARGET)
        self.assertEqual(remote_sha(self.bare, TARGET), res["merged_sha"])
        check = clone(self.bare, self.tmp / "check5")
        self.assertTrue((check / "e.txt").is_file() and (check / "concurrent.txt").is_file())

    def test_06_post_merge_regression_attributed_and_reverted(self):
        wt = clone(self.bare, self.tmp / "wt6")
        eng = self._engine()
        tests = [[sys.executable, "check.py"]]
        cs1 = self._prepare(eng, "M6", wt, "feat/m6a", "good.txt", "good\n")
        eng.commit_and_publish(cs1["changeset_id"], "feat: good", worker_id="w-M6")
        eng.integrate_changeset(cs1["changeset_id"], TARGET)
        eng.ensure_issue_and_branch("M6", wt, "feat/m6b", base_ref=TARGET, create_remote_issue=False)
        (Path(wt) / "state.txt").write_text("BROKEN\n", encoding="utf-8")
        cs2 = eng.record_changeset("M6", wt, worker_id="w-M6", files=["state.txt"], summary="bad")
        eng.commit_and_publish(cs2["changeset_id"], "feat: bad", worker_id="w-M6")
        eng.integrate_changeset(cs2["changeset_id"], TARGET)
        post = eng.verify_post_merge(wt, TARGET, tests, [cs1["changeset_id"], cs2["changeset_id"]])
        self.assertEqual(post["status"], "FAIL")
        res = eng.attribute_and_restore_regression(wt, TARGET, [cs1["changeset_id"], cs2["changeset_id"]], tests)
        self.assertTrue(res["restored"], res)
        self.assertEqual(res["culprit_changeset_id"], cs2["changeset_id"])
        self.assertTrue((Path(wt) / "good.txt").is_file())
        self.assertEqual(eng.get_changeset(cs2["changeset_id"])["post_merge_status"], "REVERTED_REGRESSION")

    def test_07_network_outage_leaves_durable_local_recovery(self):
        wt = clone(self.bare, self.tmp / "wt7")
        eng = self._engine()
        cs = self._prepare(eng, "M7", wt, "feat/m7", "f.txt", "F\n")
        g(wt, "remote", "set-url", "origin", str(self.tmp / "unreachable.git"))
        out = eng.commit_and_publish(cs["changeset_id"], "feat: m7", worker_id="w-M7")
        self.assertEqual(out["save_state"], "SYNC_QUEUED_OFFLINE")
        dead = GitHubRestAdapter(api_base_url="http://127.0.0.1:9", use_gh_cli_when_no_token=False, timeout_s=1)
        pr = eng.ensure_or_update_pr(cs["changeset_id"], TARGET, gh_adapter=dead)
        self.assertEqual(pr["status"], "SYNC_QUEUED_OFFLINE")
        self.assertTrue(g(wt, "rev-parse", "feat/m7"))
        g(wt, "remote", "set-url", "origin", str(self.bare))
        eng.reconcile_state(gh_adapter=self.gh.adapter())
        cs2 = eng.get_changeset(cs["changeset_id"])
        self.assertEqual(cs2["save_state"], "REMOTE_VERIFIED")
        self.assertEqual(remote_sha(self.bare, "feat/m7"), cs2["commit_sha"])
        self.assertEqual(len(self.gh.pulls), 1)
        self.assertEqual(cs2["pr_number"], self.gh.pulls[0]["number"])

    def test_08_cold_session_resumes_from_workgraph_git_and_receipts(self):
        wt = clone(self.bare, self.tmp / "wt8")
        eng = self._engine()
        cs = self._prepare(eng, "M8", wt, "feat/m8", "h.txt", "H\n")
        eng.commit_and_publish(cs["changeset_id"], "feat: m8", worker_id="w-M8")
        del eng
        env = os.environ.copy()
        env["PYTHONPATH"] = str(V6)
        p = subprocess.run([sys.executable, "-m", "shf.capacity_continuity", "--db", str(self.db), "resume", "--mission", "M8"],
                           cwd=str(V6), env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        ctx = json.loads(p.stdout)
        self.assertEqual(ctx["mission"]["mission_id"], "M8")
        self.assertEqual(ctx["projection"]["work_branch"], "feat/m8")
        self.assertEqual(ctx["changesets"][0]["save_state"], "REMOTE_VERIFIED")
        self.assertEqual(ctx["changesets"][0]["commit_sha"], remote_sha(self.bare, "feat/m8"))

    def test_09_uninvocable_capability_detected_and_demoted(self):
        eng = self._engine()
        script = self.tmp / "cap.py"
        script.write_text("import json;print(json.dumps({'ok':True}))\n", encoding="utf-8")
        cap = eng.register_acquired_capability(
            "cap.test", "cap test", REPO, "cap.py", [sys.executable, str(script)],
            merged_sha="deadbeef", post_merge_verified=True, cold_recovery_verified=True,
        )
        self.assertEqual(cap["maturity_level"], "C7")
        self.assertTrue(cap["is_acquired"])
        script.write_text("import sys;sys.exit(3)\n", encoding="utf-8")
        audit = eng.audit_acquired_capabilities()
        self.assertFalse(audit["ok"])
        cap2 = eng.get_capability("cap.test")
        self.assertEqual(cap2["maturity_level"], "C3")
        self.assertFalse(cap2["is_acquired"])
        self.assertEqual(cap2["status"], "DEMOTED_UNINVOCABLE")

    def test_10_unauthorized_promotion_blocked_despite_status_tampering(self):
        wt = clone(self.bare, self.tmp / "wt10")
        eng = self._engine()
        cs = self._prepare(eng, "M10", wt, "feat/m10", "z.txt", "Z\n")
        eng.commit_and_publish(cs["changeset_id"], "feat: m10", worker_id="w-M10")
        main_before = remote_sha(self.bare, "main")
        with sqlite3.connect(self.db) as c:
            c.execute("update sc_changesets set eligibility_json=? where changeset_id=?",
                      (json.dumps({"eligible": True, "go_gate": {"may_auto_merge": True}}), cs["changeset_id"]))
            # Forged S0 authorization row with a mismatching proof digest.
            c.execute("insert into sc_authorizations values(?,?,?,?,?,?,?,?,?)",
                      ("forged", "principal_merge", "main", REPO, "Amdkn", "signed_s0_mandate",
                       json.dumps({"authority": "human:amdkn", "go": True}), "0" * 64, "2026-12-21T00:00:00Z"))
            c.commit()
        with self.assertRaises(UnauthorizedPromotionError):
            eng.integrate_changeset(cs["changeset_id"], "main")
        with self.assertRaises(UnauthorizedPromotionError):
            eng.record_s0_authorization(REPO, "main", "principal_merge", "some-agent", "signed_s0_mandate", {"go": True})
        self.assertEqual(remote_sha(self.bare, "main"), main_before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
