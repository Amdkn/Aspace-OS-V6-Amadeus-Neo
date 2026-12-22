#!/usr/bin/env python3
"""Multi-process concurrency, brutal exit(70) crash recovery, health freshness,
post-restart non-double-submission, and 5 authenticity counter-proofs (GENESIS-SHF-001).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

# Portable roots (the independent reconstruction runs this suite on Linux from clean clones):
# V6 is this checkout; AMF comes from SHF_AMF_RELEASE (an Aspace_OS_V3 checkout) when set.
V6_ROOT = Path(__file__).resolve().parents[2]
_AMF_REPO = os.environ.get("SHF_AMF_RELEASE") or str(Path.home() / ".aspace" / "worktrees" / "genesis-shf-001" / "amf-v3-shf")
AMF_GW = Path(_AMF_REPO) / "10_Tech_OS" / "machine_fabric" / "gateway"
sys.path.insert(0, str(V6_ROOT))
sys.path.insert(0, str(AMF_GW))

from shf.continuity import (
    ContinuityStore,
    EffectUnknownBlockedError,
    FencingTokenRejectedError,
    MandateSpecMismatchError,
    ProvenanceVerificationError,
    sha256_hex,
    verify_receipt_authenticity,
)
from shf.amf_neo_bridge import enrich_routing_constraints
from capability_router import EffectIntent, PolymorphicCapabilityRouter, TransportAdapter


CHILD_CRASH_SCRIPT = r"""
import sys, time
sys.path.insert(0, sys.argv[1])
from shf.continuity import ContinuityStore
db = sys.argv[2]
st = ContinuityStore(db)
fence = st.acquire_lease("res-crash", "worker-crash", "m-crash", ttl_s=0.3)
st.save_checkpoint("res-crash", "m-crash", 1, "step-1", "SUCCEEDED", {"done": True}, "worker-crash", fence)
st.record_pre_effect_intent("op-crash-inflight", "m-crash", "conv-1", "fp-1234", {"step": 2})
print(fence, flush=True)
# Simulate brutal crash with NO finally/cleanup
import os
os._exit(70)
"""

CHILD_CONTEND_SCRIPT = r"""
import sys, time
sys.path.insert(0, sys.argv[1])
from shf.continuity import ContinuityStore, FencingTokenRejectedError
db, wid = sys.argv[2], sys.argv[3]
st = ContinuityStore(db)
got = []
for _ in range(15):
    try:
        f = st.acquire_lease("res-contend", wid, "m-contend", ttl_s=0.05)
        got.append(f)
        time.sleep(0.06)
    except FencingTokenRejectedError:
        time.sleep(0.02)
print(",".join(map(str, got)), flush=True)
"""


class TestMultiprocessFencingAndChaos(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="shf-mp-"))
        self.db = self.tmp / "continuity.sqlite3"

    def test_brutal_exit70_crash_recovery_and_no_double_submit(self):
        # 1. Spawn child process that checkpoints, writes IN_FLIGHT intent, then brutally crashes via os._exit(70)
        p = subprocess.run([sys.executable, "-c", CHILD_CRASH_SCRIPT, str(V6_ROOT), str(self.db)], capture_output=True, text=True, timeout=15)
        self.assertEqual(p.returncode, 70)
        old_fence = int(p.stdout.strip())

        # 2. Verify SQLite WAL integrity after brutal exit(70)
        c = sqlite3.connect(self.db)
        chk = c.execute("PRAGMA integrity_check").fetchone()[0]
        c.close()
        self.assertEqual(chk, "ok")

        # 3. Wait TTL expiry, then simulate restarted worker reclaiming lease
        time.sleep(0.4)
        st2 = ContinuityStore(self.db)
        orphans = st2.detect_orphaned_workers()
        self.assertTrue(any(o["worker_id"] == "worker-crash" for o in orphans))
        new_fence = st2.reclaim_orphan_lease("res-crash", "worker-restarted", "m-crash", ttl_s=30.0)
        self.assertGreater(new_fence, old_fence)

        # 4. Stale fence MUST be rejected
        with self.assertRaises(FencingTokenRejectedError):
            st2.save_checkpoint("res-crash", "m-crash", 2, "step-2", "SUCCEEDED", {"stale": True}, "worker-crash", old_fence)

        # 5. Post-restart PolymorphicCapabilityRouter MUST NOT resubmit IN_FLIGHT intent on alternate transport!
        alt_called = {"count": 0}
        router = PolymorphicCapabilityRouter(
            adapters={
                "harness.agent_desktop": TransportAdapter(
                    name="harness.agent_desktop",
                    health_fn=lambda: {"aggregate": "ONLINE"},
                    execute_fn=lambda intent: (alt_called.__setitem__("count", alt_called["count"] + 1) or {"state": "SUCCEEDED"}),
                    observe_fn=lambda intent: {"status": "EFFECT_UNKNOWN", "reason": "ambiguous_after_crash"},
                    reconcile_fn=lambda intent, obs: {"status": "EFFECT_UNKNOWN"},
                )
            },
            effect_ledger=st2,
        )
        res = router.route_and_execute(EffectIntent(
            effect_type="browser.tabs.read", operation_id="op-crash-inflight", mission_id="m-crash",
            target_identity={"service": "chatgpt"}, session_mode="elephant",
        ))
        self.assertEqual(res["state"], "EFFECT_UNKNOWN")
        self.assertTrue(res.get("duplicate_submission_prevented"))
        self.assertEqual(alt_called["count"], 0)

    def test_six_process_concurrent_lease_contention(self):
        procs = [
            subprocess.Popen([sys.executable, "-c", CHILD_CONTEND_SCRIPT, str(V6_ROOT), str(self.db), f"w-{i}"], stdout=subprocess.PIPE, text=True)
            for i in range(6)
        ]
        all_fences = []
        for pr in procs:
            out, _ = pr.communicate(timeout=20)
            self.assertEqual(pr.returncode, 0)
            if out.strip():
                all_fences.extend(int(x) for x in out.strip().split(",") if x)
        self.assertGreaterEqual(len(all_fences), 3)
        # Every acquired fence_seq MUST be strictly unique across all 6 OS processes!
        self.assertEqual(len(all_fences), len(set(all_fences)))

    def test_health_freshness_gating(self):
        now_ms = int(time.time() * 1000)
        stale_snap = {"captured_at_ms": now_ms - 15_000, "browser_available": True, "software_available": True}
        r_stale = enrich_routing_constraints("browser", stale_snap, max_health_age_ms=5000, now_ms=now_ms)
        self.assertFalse(r_stale["can_execute"])
        self.assertTrue(r_stale["stale_rejected"])
        self.assertEqual(r_stale["reason"], "STALE_HEALTH_SNAPSHOT")

        r_refreshed = enrich_routing_constraints(
            "browser", stale_snap, max_health_age_ms=5000, now_ms=now_ms,
            refresh_fn=lambda: {"captured_at_ms": now_ms, "browser_available": True, "software_available": True},
        )
        self.assertTrue(r_refreshed["can_execute"])
        self.assertTrue(r_refreshed["stale_rejected"])

    def test_five_authenticity_and_provenance_counter_proofs(self):
        st = ContinuityStore(self.db)
        art = self.tmp / "artifact.txt"
        art.write_text("VERIFIED_PAYLOAD", encoding="utf-8")
        art_sha = hashlib.sha256(art.read_bytes()).hexdigest()
        bundle = st.persist_receipt(
            "rcpt-5proof", "m-5proof", "op-5proof",
            produced_by="antigravity:gemini-carbon",
            verified_by="freellmapi:deepseek-v4-flash",
            payload={"ok": True, "artifact_hashes": {"art": art_sha}},
            mandate_rev="GENESIS-SHF-001-v1",
            spec_rev="ADR-0034-v1",
        )
        # Valid passes
        ok = verify_receipt_authenticity(bundle, artifact_paths={"art": str(art)})
        self.assertTrue(ok["ok"])

        # 1. Wrong mandate_rev
        with self.assertRaises(MandateSpecMismatchError):
            verify_receipt_authenticity(bundle, expected_mandate_rev="WRONG-MANDATE")
        # 2. Wrong spec_rev
        with self.assertRaises(MandateSpecMismatchError):
            verify_receipt_authenticity(bundle, expected_spec_rev="WRONG-SPEC")
        # 3. Tampered W3C PROV
        tampered = json.loads(json.dumps(bundle))
        tampered["prov"]["activity"]["urn:aspace:op:op-5proof"]["prov:type"] = "shf:Tampered"
        with self.assertRaises(ProvenanceVerificationError):
            verify_receipt_authenticity(tampered)
        # 4. Tampered artifact on disk
        art.write_text("MUTATED_AFTER_SIGN", encoding="utf-8")
        with self.assertRaises(ProvenanceVerificationError):
            verify_receipt_authenticity(bundle, artifact_paths={"art": str(art)})
        # 5. Same provider family reviewer rejected
        same_prov = st.persist_receipt(
            "rcpt-same", "m-same", "op-same",
            produced_by="antigravity:gemini-carbon",
            verified_by="google:gemini-flash",
            payload={"ok": True},
        )
        with self.assertRaises(ProvenanceVerificationError):
            verify_receipt_authenticity(same_prov)


if __name__ == "__main__":
    unittest.main()
