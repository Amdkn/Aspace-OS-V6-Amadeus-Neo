"""Counter-proofs for Quota-aware Continuity and the C8 maturity rule (ADR 0035 amendment).

Real SQLite WorkGraph, real git repo + bare remote, real separate OS processes for the
interrupted agent and for the successor. No success is simulated.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

V6 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V6))

from shf.capacity_continuity import SourceControlCapacityEngine  # noqa: E402
from shf.continuity import FencingTokenRejectedError  # noqa: E402
from shf.quota_continuity import (  # noqa: E402
    NoEligibleAgentError,
    QuotaAwareContinuity,
    classify_provider_signal,
)

GIT_ID = ["-c", "user.name=shf-test", "-c", "user.email=shf-test@example.invalid"]
REPO = "Amdkn/shf-test"
TARGET = "release/test"
RES = "mission:QA"

AGENTS = [
    {"agent_id": "claude-code", "provider": "anthropic", "authorized": True, "capabilities": ["code"]},
    {"agent_id": "rogue-bot", "provider": "openai", "authorized": False, "capabilities": ["code"]},
    {"agent_id": "gemini-antigravity", "provider": "google", "authorized": True, "capabilities": ["code"]},
    {"agent_id": "gpt-codex", "provider": "openai", "authorized": True, "capabilities": ["docs"]},
]


def g(cwd, *args):
    p = subprocess.run(["git", *GIT_ID, *args], cwd=str(cwd), capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr}")
    return p.stdout.strip()


def make_remote_and_clone(tmp: Path) -> Path:
    bare = tmp / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    wt = tmp / "wt"
    subprocess.run(["git", "clone", str(bare), str(wt)], check=True, capture_output=True)
    (wt / "README.md").write_text("seed\n", encoding="utf-8")
    g(wt, "add", "-A")
    g(wt, "commit", "-m", "seed")
    g(wt, "push", "origin", "main")
    g(wt, "checkout", "-b", TARGET)
    g(wt, "push", "-u", "origin", TARGET)
    return wt


def run_child(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        cwd=str(V6), capture_output=True, text=True, timeout=120,
    )


class QuotaAwareContinuityCounterProofs(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="shf_qc_", ignore_cleanup_errors=True)
        self.tmp = Path(self._td.name)
        self.db = self.tmp / "wg.sqlite3"
        self.eng = SourceControlCapacityEngine(self.db)
        self.eng.materialize_intent("INT-QA", "ADR-0035", "QA", "Quota mission", REPO, integration_target=TARGET)
        self.qc = QuotaAwareContinuity(self.eng, AGENTS)

    def tearDown(self):
        self._td.cleanup()

    def _lease(self, agent="claude-code"):
        return self.eng.continuity.acquire_lease(RES, agent, "QA", ttl_s=300)

    def _handoff(self, fence, signal="HTTP 429 Too Many Requests: weekly quota exhausted", **kw):
        return self.qc.handoff_on_unavailability(
            "QA", RES, "claude-code", "anthropic", fence, 2, "step-2",
            {"draft": "half done", "files": ["a.txt"]}, signal, required_capability="code", **kw,
        )

    def test_qa01_signal_classification_no_false_positive(self):
        self.assertEqual(classify_provider_signal({"status": 429, "message": "rate limit"}), "RATE_LIMITED")
        self.assertEqual(classify_provider_signal("You have exhausted your weekly quota"), "QUOTA_EXHAUSTED")
        self.assertEqual(classify_provider_signal("529 Overloaded"), "OVERLOADED")
        self.assertIsNone(classify_provider_signal("AssertionError: expected 3 got 4"))
        with self.assertRaises(ValueError):
            self._handoff(self._lease(), signal="SyntaxError in user code")

    def test_qa02_checkpoint_saved_and_lease_released_cleanly(self):
        f = self._lease()
        h = self._handoff(f)
        cps = self.eng.continuity.load_checkpoints("QA")
        self.assertEqual(cps[-1]["payload"]["draft"], "half done")
        self.assertEqual(cps[-1]["state"], "SUSPENDED_PROVIDER_UNAVAILABLE")
        self.assertEqual(h["checkpoint_sha256"], cps[-1]["sha256"])
        self.assertEqual(h["outcome"], "HANDED_OFF")

    def test_qa03_successor_skips_exhausted_and_unauthorized(self):
        self.qc.detect_unavailability("openai", "429 rate limit")
        h = self._handoff(self._lease())
        self.assertEqual(h["to_agent"], "gemini-antigravity")
        self.assertNotIn(h["to_agent"], {"rogue-bot", "claude-code"})

    def test_qa04_no_eligible_agent_parks_durably_without_holding_lease(self):
        self.qc.detect_unavailability("google", "RESOURCE_EXHAUSTED quota")
        h = self._handoff(self._lease())
        self.assertEqual(h["outcome"], "PARKED_DURABLE")
        self.assertIsNone(h["to_agent"])
        with self.eng.continuity._con() as c:
            self.assertIsNone(c.execute("select * from leases where resource_id=?", (RES,)).fetchone())
        self.assertEqual(self.eng.continuity.load_checkpoints("QA")[-1]["payload"]["draft"], "half done")
        self.qc.mark_available("google")
        adopted = self.qc.adopt_parked("QA", RES, required_capability="code")
        self.assertEqual(adopted["to_agent"], "gemini-antigravity")

    def test_qa05_handoff_is_idempotent(self):
        f = self._lease()
        h1 = self._handoff(f)
        h2 = self._handoff(f)
        self.assertEqual(h1["handoff_id"], h2["handoff_id"])
        self.assertEqual(h1["to_fence"], h2["to_fence"])
        with self.eng.continuity._con() as c:
            self.assertEqual(c.execute("select count(*) from qc_handoffs").fetchone()[0], 1)

    def test_qa06_original_agent_fenced_after_handoff(self):
        f = self._lease()
        h = self._handoff(f)
        with self.assertRaises(FencingTokenRejectedError):
            self.eng.continuity.save_checkpoint(RES, "QA", 3, "step-3", "DONE", {"late": True}, "claude-code", f)
        r = self.qc.submit_result("QA", RES, "step-2", "claude-code", f, {"late": "result"})
        self.assertFalse(r["accepted"])
        self.assertTrue(r["reason"].startswith("STALE_OR_FOREIGN_AGENT"))
        self.assertTrue(self.qc.submit_result("QA", RES, "step-2", h["to_agent"], h["to_fence"], {"ok": 1})["accepted"])

    def test_qa07_reset_window_restores_provider(self):
        self.qc.detect_unavailability("anthropic", "429", reset_at="2000-01-01T00:00:00Z")
        self.assertEqual(self.qc.provider_state("anthropic"), "AVAILABLE")
        self.qc.detect_unavailability("anthropic", "429", reset_at="2999-01-01T00:00:00Z")
        self.assertEqual(self.qc.provider_state("anthropic"), "RATE_LIMITED")

    def test_qa08_reconcile_without_duplicates(self):
        h = self._handoff(self._lease())
        a, fa = h["to_agent"], h["to_fence"]
        out = self.qc.reconcile("QA", RES, [
            {"step_id": "step-2", "agent_id": a, "fence_seq": fa, "output": {"v": 1}},
            {"step_id": "step-2", "agent_id": a, "fence_seq": fa, "output": {"v": 1}},
            {"step_id": "step-3", "agent_id": a, "fence_seq": fa, "output": {"v": 2}},
            {"step_id": "step-3", "agent_id": "claude-code", "fence_seq": 1, "output": {"v": 9}},
        ])
        self.assertEqual(out["unique_steps"], 2)
        self.assertEqual(len(out["accepted"]), 2)
        reasons = sorted(r["reason"].split(":")[0] for r in out["rejected"])
        self.assertEqual(reasons, ["DUPLICATE_STEP_RESULT", "STALE_OR_FOREIGN_AGENT"])

    def test_qa09_cross_process_quota_handoff_and_resume_from_changeset(self):
        wt = make_remote_and_clone(self.tmp)
        child_a = run_child(f"""
            import json, os
            from shf.capacity_continuity import SourceControlCapacityEngine
            from shf.quota_continuity import QuotaAwareContinuity
            agents = {json.dumps(AGENTS)!r}
            eng = SourceControlCapacityEngine(r'{self.db}')
            eng.ensure_issue_and_branch('QA', r'{wt}', 'feat/qa', base_ref='{TARGET}', create_remote_issue=False)
            open(r'{wt}/a.txt','w').write('A\\n')
            eng.record_changeset('QA', r'{wt}', worker_id='claude-code', files=['a.txt'], summary='qa', changeset_id='cs-qa')
            eng.commit_and_publish('cs-qa', 'feat: qa', worker_id='claude-code', push=True)
            qc = QuotaAwareContinuity(eng, json.loads(agents))
            f = eng.continuity.acquire_lease('{RES}', 'claude-code', 'QA', ttl_s=300)
            h = qc.handoff_on_unavailability('QA', '{RES}', 'claude-code', 'anthropic', f, 1, 'step-1',
                {{'next': 'write b.txt'}}, '429 weekly limit reached', required_capability='code')
            print(json.dumps(h), flush=True)
            os._exit(70)  # brutal death of the exhausted agent, nothing else is flushed
        """)
        self.assertEqual(child_a.returncode, 70, child_a.stderr)
        h = json.loads(child_a.stdout.strip().splitlines()[-1])
        self.assertEqual(h["to_agent"], "gemini-antigravity")
        child_b = run_child(f"""
            import json
            from shf.capacity_continuity import SourceControlCapacityEngine
            from shf.quota_continuity import QuotaAwareContinuity
            agents = {json.dumps(AGENTS)!r}
            eng = SourceControlCapacityEngine(r'{self.db}')
            qc = QuotaAwareContinuity(eng, json.loads(agents))
            ctx = qc.resume_for('QA', '{RES}', 'gemini-antigravity', {h['to_fence']})
            r1 = qc.submit_result('QA', '{RES}', 'step-1', 'gemini-antigravity', {h['to_fence']}, {{'wrote': 'b.txt'}})
            r2 = qc.submit_result('QA', '{RES}', 'step-1', 'gemini-antigravity', {h['to_fence']}, {{'wrote': 'b.txt'}})
            print(json.dumps({{'ctx': ctx, 'r1': r1, 'r2': r2}}))
        """)
        self.assertEqual(child_b.returncode, 0, child_b.stderr)
        res = json.loads(child_b.stdout.strip().splitlines()[-1])
        self.assertEqual(res["ctx"]["work_in_progress"], {"next": "write b.txt"})
        self.assertEqual(res["ctx"]["changesets"], ["cs-qa"])
        self.assertTrue(res["r1"]["accepted"])
        self.assertEqual(res["r2"]["reason"], "DUPLICATE_STEP_RESULT")
        cs = self.eng.get_changeset("cs-qa")
        self.assertEqual(cs["save_state"], "REMOTE_VERIFIED")

    def test_qa11_dedupe_is_per_run_not_per_mission(self):
        # Regression found by the golden run: a second run of the same mission had its steps
        # rejected as duplicates of the first run.
        st = self.eng.continuity
        f1 = st.acquire_lease("run:1", "gemini-antigravity", "QA", ttl_s=300)
        f2 = st.acquire_lease("run:2", "gemini-antigravity", "QA", ttl_s=300)
        self.assertTrue(self.qc.submit_result("QA", "run:1", "G3", "gemini-antigravity", f1, {"v": 1})["accepted"])
        self.assertTrue(self.qc.submit_result("QA", "run:2", "G3", "gemini-antigravity", f2, {"v": 1})["accepted"])
        self.assertFalse(self.qc.submit_result("QA", "run:2", "G3", "gemini-antigravity", f2, {"v": 1})["accepted"])
        self.assertEqual(self.qc.reconcile("QA", "run:2", [])["unique_steps"], 1)
        # Quota exhaustion sent as HTTP 429 is classified as the longer outage.
        self.assertEqual(classify_provider_signal({"status": 429, "message": "weekly quota exhausted"}), "QUOTA_EXHAUSTED")

    def test_qa12_resume_uses_the_sealed_handoff_checkpoint(self):
        # Regression found by the golden run: resume picked a later checkpoint written by another run.
        h = self._handoff(self._lease())
        st = self.eng.continuity
        other = st.acquire_lease("run:other", "gpt-codex", "QA", ttl_s=300)
        st.save_checkpoint("run:other", "QA", 9, "other-step", "DONE", {"other": True}, "gpt-codex", other)
        ctx = self.qc.resume_for("QA", RES, h["to_agent"], h["to_fence"])
        self.assertEqual(ctx["work_in_progress"], {"draft": "half done", "files": ["a.txt"]})
        self.assertEqual(ctx["resume_from_step_id"], "step-2")

    def test_qa10_c8_requires_verified_autonomous_maintenance(self):
        script = self.tmp / "cap.py"
        script.write_text("print('ok')\n", encoding="utf-8")
        base = dict(name="cap", repo=REPO, entrypoint="cap.py", invoke_cmd=[sys.executable, str(script)],
                    merged_sha="deadbeef", post_merge_verified=True, cold_recovery_verified=True,
                    antifragile_lesson_id="AF-LESSON-X")
        self.assertEqual(self.eng.register_acquired_capability("cap.x", **base)["maturity_level"], "C7")
        good = {"kind": "autonomous_maintenance", "capability_id": "cap.x", "regression_detected": True,
                "repaired": True, "reverify_probe_receipt_sha256": "a" * 64, "human_intervention": False}
        st = self.eng.continuity
        st.persist_receipt("m-human", "QA", "maint", "human:amdkn", good, verified_by="amadeus:verifier")
        st.persist_receipt("m-self", "QA", "maint", "amadeus:maintainer", good, verified_by="amadeus:maintainer")
        st.persist_receipt("m-noregr", "QA", "maint", "amadeus:maintainer", {**good, "regression_detected": False}, verified_by="amadeus:verifier")
        st.persist_receipt("m-ok", "QA", "maint", "amadeus:maintainer", good, verified_by="amadeus:verifier")
        for rid in ("m-human", "m-self", "m-noregr", "missing"):
            lvl = self.eng.register_acquired_capability("cap.x", autonomous_maintenance_receipt_id=rid, **base)["maturity_level"]
            self.assertEqual(lvl, "C7", rid)
        with st._con() as c:
            row = c.execute("select receipt_json from receipts where receipt_id='m-ok'").fetchone()
            tampered = json.loads(row[0])
            tampered["payload"]["capability_id"] = "cap.other"
            c.execute("insert into receipts select 'm-tampered', mission_id, operation_id, produced_by, verified_by, ?, prov_json, sha256, created_at from receipts where receipt_id='m-ok'", (json.dumps(tampered),))
            c.commit()
        self.assertEqual(self.eng.register_acquired_capability("cap.x", autonomous_maintenance_receipt_id="m-tampered", **base)["maturity_level"], "C7")
        cap = self.eng.register_acquired_capability("cap.x", autonomous_maintenance_receipt_id="m-ok", **base)
        self.assertEqual(cap["maturity_level"], "C8")
        self.assertEqual(cap["status"], "ACQUIRED_AUTONOMOUS")


if __name__ == "__main__":
    unittest.main(verbosity=2)
