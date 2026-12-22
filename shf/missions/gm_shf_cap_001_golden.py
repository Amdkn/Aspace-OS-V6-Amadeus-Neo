"""GM-SHF-CAP-001 — Golden run: authenticated Chrome + AMF catalogue + WorkGraph + resume.

Two separate OS processes, one mission lease:

  phase1 (agent claude-code, provider anthropic)
    G1  AMF gateway health                       (amf_health)
    G2  authenticated Chrome, read-only          (amf_execute browser.tabs.read)
    --  provider unavailability (quota)          -> Quota-aware Continuity:
        checkpoint WIP, release lease, hand off; process dies (os._exit(75))
  phase2 (agent amadeus-resume-worker, provider local)
    resume from WorkGraph checkpoints + changesets
    G3  AMF API catalogue contract, live         (harness.api_anything execute_contract)
    G4  5th engine invoked from AMADEUS via AMF  (machine.process.start/read -> audit-capabilities)
    G5  duplicate replay of G2 must be rejected, then reconcile + WorkGraph receipt

Privacy: Chrome tab titles and URLs never leave the process; only counts and the
AMF effect digest are kept. Nothing is written to a page, nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse

from ..amf_gateway_client import AmfGatewayClient
from ..capacity_continuity import SourceControlCapacityEngine
from ..continuity import sha256_hex
from ..quota_continuity import QuotaAwareContinuity

MISSION_ID = "GM-SHF-CAP-001"
AGENTS = [
    {"agent_id": "claude-code", "provider": "anthropic", "authorized": True, "capabilities": ["golden"]},
    {"agent_id": "amadeus-resume-worker", "provider": "local", "authorized": True, "capabilities": ["golden"]},
]
# Replayed, real signal: the Antigravity session of 2026-12-21 stopped on exhausted Claude+GPT quotas.
QUOTA_SIGNAL = {"status": 429, "message": "weekly quota exhausted for Claude+GPT models (Antigravity, 2026-12-21)"}


def _resource(run_id: str) -> str:
    return f"golden:{MISSION_ID}:{run_id}"


def _engine(db: str) -> SourceControlCapacityEngine:
    return SourceControlCapacityEngine(db)


def _step(qc: QuotaAwareContinuity, run_id: str, agent: str, fence: int, idx: int, step_id: str, output: Dict[str, Any]) -> Dict[str, Any]:
    step_id = f"{run_id}/{step_id}"  # checkpoints are mission-scoped: keep each run's steps distinct
    qc.store.save_checkpoint(_resource(run_id), MISSION_ID, idx, step_id, "DONE", output, agent, fence)
    return qc.submit_result(MISSION_ID, _resource(run_id), step_id, agent, fence, output)


def phase1(db: str, run_id: str, out_dir: Path) -> int:
    eng = _engine(db)
    qc = QuotaAwareContinuity(eng, AGENTS)
    qc.mark_available("local")
    agent = "claude-code"
    fence = eng.continuity.acquire_lease(_resource(run_id), agent, MISSION_ID, ttl_s=900)
    amf = AmfGatewayClient()
    health = amf.call("amf_health", {})
    g1 = {"gateway": (health or {}).get("gateway", {}).get("aggregate") if isinstance(health, dict) else None,
          "health_sha256": sha256_hex(health)}
    if isinstance(health, dict):
        g1["backends"] = {k: (v or {}).get("aggregate") for k, v in health.items() if isinstance(v, dict) and "aggregate" in v}
    r1 = _step(qc, run_id, agent, fence, 1, "G1-amf-health", g1)
    tabs = amf.execute("browser.tabs.read", "read", f"{MISSION_ID}-{run_id}-G2-tabs", {}, "read")
    tab_list = tabs.get("tabs") or [] if isinstance(tabs, dict) else []
    hosts = [(urlparse(t.get("url") or "").hostname or "") for t in tab_list]
    g2 = {
        "state": tabs.get("state") if isinstance(tabs, dict) else None,
        "authenticated_session": tabs.get("session_id") if isinstance(tabs, dict) else None,
        "fencing_token": tabs.get("fencing_token") if isinstance(tabs, dict) else None,
        "tab_count": len(tab_list),
        "github_tab_count": sum(1 for h in hosts if h.endswith("github.com")),
        "effect_digest": tabs.get("effect_digest") if isinstance(tabs, dict) else None,
    }
    del tabs, tab_list, hosts
    r2 = _step(qc, run_id, agent, fence, 2, "G2-chrome-tabs-read", g2)
    h = qc.handoff_on_unavailability(
        MISSION_ID, _resource(run_id), agent, "anthropic", fence, 3, f"{run_id}/G3-pending",
        {"next_step": "G3-amf-catalog", "completed": ["G1-amf-health", "G2-chrome-tabs-read"], "g2_replay": g2},
        QUOTA_SIGNAL, required_capability="golden",
    )
    out = {"phase": 1, "pid": os.getpid(), "fence": fence, "results": [r1, r2], "g1": g1, "g2": g2, "handoff": h}
    (out_dir / f"golden-{run_id}-phase1.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False), flush=True)
    os._exit(75)  # the exhausted agent dies brutally; nothing after this point runs


def phase2(db: str, run_id: str, v6_release: str, out_dir: Path) -> int:
    eng = _engine(db)
    qc = QuotaAwareContinuity(eng, AGENTS)
    with qc._con() as c:
        h = c.execute("select * from qc_handoffs where mission_id=? and resource_id=? order by from_fence desc limit 1",
                      (MISSION_ID, _resource(run_id))).fetchone()
    if not h or not h["to_agent"]:
        print(json.dumps({"ok": False, "error": "NO_HANDOFF"}))
        return 2
    agent, fence = h["to_agent"], int(h["to_fence"])
    ctx = qc.resume_for(MISSION_ID, _resource(run_id), agent, fence)
    amf = AmfGatewayClient()
    cat = amf.execute("harness.api_anything", "execute_contract", f"{MISSION_ID}-{run_id}-G3-catalog", {"contract_id": "aspace-amf-m0-health"}, "read")
    ev = (cat or {}).get("evidence") or {}
    g3 = {"state": cat.get("state"), "contract_id": ev.get("contract_id"), "contract_version": ev.get("contract_version"),
          "http_status": ev.get("http_status"), "effect_digest": cat.get("effect_digest")}
    r3 = _step(qc, run_id, agent, fence, 3, "G3-amf-catalog", g3)
    db_abs = str(Path(db).resolve())
    # The deployed AMF process broker derives the session id from the payload fingerprint only
    # (fixed in AMF, see GM-SHF-CAP-001 lesson AF-LESSON-AMF-PROCESS-SESSION-COLLISION), so an
    # identical argv launched twice collides. A run-scoped, inert warning filter keeps argv unique.
    start = amf.execute("machine.process.start", "start", f"{MISSION_ID}-{run_id}-G4-engine-start", {
        "argv": [str(Path(sys.executable).with_name("pythonw.exe")), "-W", f"ignore::DeprecationWarning:golden_{run_id}",
                 "-m", "shf.capacity_continuity", "--db", db_abs, "audit-capabilities", "--cwd", v6_release],
        "cwd": v6_release,
    }, "consequential", scope=f"process:root:{Path.home()}")
    sid = ((start or {}).get("result") or {}).get("session_id")
    read: Dict[str, Any] = {}
    for _ in range(60 if sid else 0):
        time.sleep(2)
        read = amf.execute("machine.process.read", "read", f"{MISSION_ID}-{run_id}-G4-engine-read-{_}", {"session_id": sid, "stream": "stdout"}, "read", scope=f"process:root:{Path.home()}")
        if not ((read or {}).get("result") or {}).get("running", True):
            break
    text = ((read or {}).get("result") or {}).get("text") or ""
    audit = json.loads(text) if text.strip().startswith("{") else {"raw": text[:500]}
    g4 = {"start_state": (start or {}).get("state"), "start_evidence": (start or {}).get("evidence") if (start or {}).get("state") != "SUCCEEDED" else None,
          "policy": ((start or {}).get("policy") or {}).get("decision"),
          "read_state": (read or {}).get("state"), "audit_ok": audit.get("ok"), "verified": audit.get("verified"),
          "demoted": audit.get("demoted")}
    r4 = _step(qc, run_id, agent, fence, 4, "G4-engine-via-amf", g4)
    dup = qc.submit_result(MISSION_ID, _resource(run_id), f"{run_id}/G2-chrome-tabs-read", agent, fence, (ctx["work_in_progress"] or {}).get("g2_replay") or {})
    stale = qc.submit_result(MISSION_ID, _resource(run_id), "G5-final", "claude-code", int(h["from_fence"]), {"late": True})
    rec = qc.reconcile(MISSION_ID, _resource(run_id), [])
    payload = {
        "kind": "golden_mission_run", "run_id": run_id, "resumed_from": ctx["resume_from_step_id"],
        "completed_before_handoff": ctx["completed_steps"], "handoff": {k: h[k] for k in h.keys()},
        "g3": g3, "g4": g4, "duplicate_replay": dup, "stale_agent_write": stale,
        "unique_steps": rec["unique_steps"], "ledger_sha256": rec["ledger_sha256"],
    }
    receipt = eng.continuity.persist_receipt(f"{MISSION_ID}-golden-{run_id}", MISSION_ID, f"golden-{run_id}", agent, payload,
                                             verified_by="amadeus:golden-verifier")
    ok = (g3.get("state") == "SUCCEEDED" and g4.get("audit_ok") is True and dup.get("reason") == "DUPLICATE_STEP_RESULT"
          and not stale.get("accepted") and rec["unique_steps"] == 4)
    eng.continuity.release_lease(_resource(run_id), agent, fence)
    out = {"phase": 2, "pid": os.getpid(), "ok": ok, "results": [r3, r4], "payload": payload, "receipt_sha256": receipt["sha256"]}
    (out_dir / f"golden-{run_id}-phase2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False), flush=True)
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="shf.missions.gm_shf_cap_001_golden")
    ap.add_argument("--db", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out-dir", default=str(Path.home() / ".aspace" / "shf-runtime" / "receipts"))
    ap.add_argument("--v6-release", default=None)
    ap.add_argument("phase", choices=["phase1", "phase2"])
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.phase == "phase1":
        return phase1(a.db, a.run_id, out_dir)
    return phase2(a.db, a.run_id, a.v6_release or str(Path.cwd()), out_dir)


if __name__ == "__main__":
    sys.exit(main())
