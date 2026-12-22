"""Ratification readiness check for ADR 0034 and ADR 0035 (S0 prerogative stays with Amadeus).

Re-executes, from the current trees, one executable proof per invariant and emits a JSON
report with a SHA-256. It ratifies nothing and changes no ADR status: it only says, per
invariant, whether its proof ran green right now.

Usage:
  python governance/adr_ratification_check.py --amf <Aspace_OS_V3 checkout> --ccw <codex-chatgpt-web checkout> [--out report.json]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List

V6 = Path(__file__).resolve().parents[1]


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _run(cmd: List[str], cwd: Path, timeout: int = 900) -> Dict[str, Any]:
    exe = shutil.which(cmd[0]) or cmd[0]
    p = subprocess.run([exe, *cmd[1:]], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    tail = (p.stdout + "\n" + p.stderr).strip().splitlines()[-6:]
    return {"ok": p.returncode == 0, "rc": p.returncode, "cmd": " ".join(cmd), "tail": tail}


def _py_unittest(target: str) -> Dict[str, Any]:
    return _run([sys.executable, "-W", "ignore", "-m", "unittest", target], V6)


def _router_check(amf: Path) -> Dict[str, Any]:
    path = amf / "10_Tech_OS" / "machine_fabric" / "gateway" / "capability_router.py"
    spec = importlib.util.spec_from_file_location("amf_capability_router", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    calls: List[str] = []

    def adapter(name: str, state: str) -> Any:
        def ex(intent):
            calls.append(name)
            return {"state": state, "error": state}
        return mod.TransportAdapter(name=name, health_fn=lambda: {"aggregate": "ONLINE"}, execute_fn=ex)

    def intent(op: str) -> Any:
        return mod.EffectIntent(effect_type="api.authorized.call", operation_id=op, mission_id="ADR-CHECK",
                                target_identity={"service": "probe"}, payload={})

    calls.clear()
    r = mod.PolymorphicCapabilityRouter({"official_api": adapter("official_api", "DENIED"), "mcp_native": adapter("mcp_native", "SUCCEEDED")})
    denied = r.route_and_execute(intent("adr-check-refusal"))
    refusal_ok = denied.get("state") == "DENIED" and denied.get("fallback_blocked_by_policy") is True and calls == ["official_api"]
    calls.clear()
    r2 = mod.PolymorphicCapabilityRouter({"official_api": adapter("official_api", "EFFECT_UNKNOWN"), "mcp_native": adapter("mcp_native", "SUCCEEDED")})
    unknown = r2.route_and_execute(intent("adr-check-unknown"))
    unknown_ok = unknown.get("state") == "EFFECT_UNKNOWN" and unknown.get("duplicate_submission_prevented") is True and calls == ["official_api"]
    return {"refusal_not_bypassed": refusal_ok, "effect_unknown_blocks_resubmit": unknown_ok,
            "refusal_state": denied.get("state"), "unknown_state": unknown.get("state")}


def _antifragility_check() -> Dict[str, Any]:
    sys.path.insert(0, str(V6))
    from shf.antifragility import AntifragilityEngine, UntestedRepairPromotionError
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        eng = AntifragilityEngine(Path(td) / "af.sqlite3")
        eng.record_incident_repair("L-untested", "probe", "check", "n", {"a": 1})
        eng.record_incident_repair("L-noreceipt", "probe", "check", "n", {"a": 1}, regression_test_id="t", regression_test_passed=True)
        eng.record_incident_repair("L-ok", "probe", "check", "n", {"a": 1}, regression_test_id="t", regression_test_passed=True, receipt_sha256="a" * 64)
        refused = []
        for lid in ("L-untested", "L-noreceipt"):
            try:
                eng.promote_repair_to_catalog(lid)
            except UntestedRepairPromotionError:
                refused.append(lid)
        promoted = bool(eng.promote_repair_to_catalog("L-ok").get("promoted"))
    return {"ok": refused == ["L-untested", "L-noreceipt"] and promoted, "refused": refused, "promoted_with_test_and_receipt": promoted}


def _static_checks() -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for adr in ("0034-sovereign-harness-fabric-v6.md", "0035-source-control-capacity-continuity-engine.md"):
        lines = (V6 / "docs" / "adr" / adr).read_text(encoding="utf-8").splitlines()
        out[adr] = {"status_line_3": lines[2] if len(lines) > 2 else None, "proposed": len(lines) > 2 and "Statut : Proposée" in lines[2]}
    rules = json.loads((V6 / "governance" / "go_rules.json").read_text(encoding="utf-8"))
    ids = sorted(str(r.get("id")) for r in rules.get("rules", []) if isinstance(r, dict))
    out["go_rules_ids"] = ids
    out["go_rules_g1_g6_present"] = all(f"G{i}" in ids for i in range(1, 7))
    out["go_rules_sha256_lf"] = hashlib.sha256((V6 / "governance" / "go_rules.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    man = V6 / "registry" / "shf_cross_repo_manifest_v6.json"
    if man.is_file():
        pinned = (json.loads(man.read_text(encoding="utf-8")).get("contracts_sha256") or {}).get("governance/go_rules.json")
        out["go_rules_matches_manifest_pin"] = pinned == out["go_rules_sha256_lf"] if pinned else None
    reg = json.loads((V6 / "registry" / "shf_foundations_v6.json").read_text(encoding="utf-8"))
    out["c8_claims"] = [c["id"] for c in reg.get("acquired_capabilities", []) if c.get("maturity_level") == "C8"]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--amf", required=True)
    ap.add_argument("--ccw", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    amf, ccw = Path(a.amf).resolve(), Path(a.ccw).resolve()
    # Sub-tests (e.g. the chaos suite) locate the AMF gateway through this variable;
    # pass the checkout given on the command line so the proof runs on any machine.
    os.environ["SHF_AMF_RELEASE"] = str(amf)
    static = _static_checks()
    router = _router_check(amf)
    af = _antifragility_check()
    checks: Dict[str, Dict[str, Any]] = {}

    def add(key: str, statement: str, fn: Callable[[], Dict[str, Any]]) -> None:
        try:
            res = fn()
        except Exception as exc:  # a proof that cannot run is not green
            res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        checks[key] = {"invariant": statement, **res}

    add("0034.I1", "Aucun fallback silencieux vers Electron ni changement silencieux de mode",
        lambda: _run(["node", "--test", "--test-name-pattern=forbids silent electron-webview fallback", "tests/local-chrome-cdp.test.cjs"], ccw / "launcher"))
    add("0034.I2", "Un refus légitime n'est jamais contourné par un transport alternatif", lambda: {"ok": router["refusal_not_bypassed"], **router})
    add("0034.I3", "Un effet en vol interrompu reste EFFECT_UNKNOWN jusqu'à réconciliation",
        lambda: {**_py_unittest("shf.tests.test_multiprocess_fencing_and_chaos.TestMultiprocessFencingAndChaos.test_brutal_exit70_crash_recovery_and_no_double_submit"),
                 "router_effect_unknown_blocks_resubmit": router["effect_unknown_blocks_resubmit"]})
    add("0034.I4", "La présence du texte d'un prompt ne prouve jamais son exécution complète",
        lambda: _run(["bun", "test", "tests/temporal-readiness.test.ts"], ccw))
    add("0034.I5", "Toute réparation antifragile exige un test de régression vert et un reçu SHA-256 avant promotion", lambda: af)
    add("0034.I6", "Les couloirs post-LLM restent présents et indépendants",
        lambda: {"ok": (V6 / "neo" / "r04").is_dir(), "neo_r04_present": (V6 / "neo" / "r04").is_dir()})
    add("0034.G", "Aucune règle bloquante G1–G6 affaiblie",
        lambda: {**_run([sys.executable, "-W", "ignore", "-m", "unittest", "discover", "-s", "governance/tests", "-p", "test_go_gate.py"], V6),
                 "g1_g6_present": static["go_rules_g1_g6_present"],
                 "matches_manifest_pin": static.get("go_rules_matches_manifest_pin")})
    add("0035.P", "Protocole ISSUE→COMMIT→PUSH→PR→MERGE EARLY→POST-MERGE VERIFY, sauvegarde locale/distante/fusion séparées, baux, garde anti-secrets, cible concurrente, attribution de régression, anti-tampering, panne réseau",
        lambda: _py_unittest("shf.tests.test_capacity_continuity_antifragility"))
    qa = _py_unittest("shf.tests.test_quota_aware_continuity")
    add("0035.C", "Échelle C0–C8 : déclassement des capacités non invocables, C8 seulement avec maintenance autonome vérifiée",
        lambda: {**qa, "ok": qa["ok"] and static["c8_claims"] == [], "registry_c8_claims": static["c8_claims"]})
    add("0035.A1", "Quota-aware Continuity (amendement A1)", lambda: qa)

    report = {
        "schema": "aspace.adr.ratification-readiness.v1",
        "adrs": ["0034", "0035"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "static": static,
        "checks": checks,
        "all_green": all(c.get("ok") for c in checks.values()) and all(v["proposed"] for k, v in static.items() if k.endswith(".md")),
        "note": "Readiness only. Ratification (Statut : Proposée -> Acceptée) remains an S0 act of Amadeus.",
    }
    report["sha256"] = _sha(report)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text)
    return 0 if report["all_green"] else 1


if __name__ == "__main__":
    sys.exit(main())
