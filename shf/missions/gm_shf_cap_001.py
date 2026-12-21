"""Golden Mission GM-SHF-CAP-001 — acquisition réelle de la capacité amadeus.shf.workspace_drift_radar.

Phase BUILD (ce processus), entièrement par le 5e moteur (ADR 0035) :
  intention A0 -> mission WorkGraph -> Issue -> branche -> sélection AMF -> test -> commit (LOCAL_SAVED)
  -> push vérifié (REMOTE_VERIFIED) -> PR -> CI verte sur GitHub -> admissibilité recalculée
  -> fusion --no-ff dans release/genesis-shf-001 -> tests post-fusion -> enregistrement C6
  -> point de reprise écrit, puis FIN DU PROCESSUS.

La phase COLD est un autre processus OS, sans contexte :
  python -m shf.capacity_continuity --db <db> --registry <registry> cold-acquire-verify \
      --mission GM-SHF-CAP-001 --capability amadeus.shf.workspace_drift_radar --cwd <checkout release>

    python -m shf.missions.gm_shf_cap_001 build --release-worktree PATH
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from shf.amf_neo_bridge import enrich_routing_constraints, probe_amf_health_snapshot
from shf.antifragility import AntifragilityEngine
from shf.capacity_continuity import GitHubRestAdapter, SourceControlCapacityEngine
from shf.continuity import canonical_json, now_iso, sha256_hex

MISSION_ID = "GM-SHF-CAP-001"
INTENT_REF = "INTENT-SHF-CAP-001"
SPEC_REF = "docs/adr/0035-source-control-capacity-continuity-engine.md"
CAPABILITY_ID = "amadeus.shf.workspace_drift_radar"
REPO = "Amdkn/Aspace-OS-V6-Amadeus-Neo"
TARGET = "release/genesis-shf-001"
BRANCH = "feat/gm-shf-cap-001-drift-radar"
LESSON_ID = "AF-LESSON-SHF-NARROW-FETCH-REFSPEC"
RUNTIME = Path.home() / ".aspace" / "shf-runtime"
DB = RUNTIME / "workgraph_shf.sqlite3"
AF_DB = RUNTIME / "antifragility.sqlite3"
RECEIPTS = RUNTIME / "receipts"
V6 = Path(__file__).resolve().parents[2]
FILES = [
    "shf/capabilities/__init__.py",
    "shf/capabilities/workspace_drift_radar.py",
    "shf/tests/test_workspace_drift_radar.py",
    "shf/missions/__init__.py",
    "shf/missions/gm_shf_cap_001.py",
    "shf/capacity_continuity.py",
]


def _py(*args: str) -> List[str]:
    return [sys.executable, *args]


def wait_for_green_checks(pr_number: int, timeout_s: int = 1200) -> Dict[str, Any]:
    """Merge green only : attend que tous les contrôles GitHub de la PR soient terminés et verts."""
    deadline = time.time() + timeout_s
    last: List[Dict[str, Any]] = []
    while time.time() < deadline:
        proc = subprocess.run(
            ["gh", "pr", "view", str(pr_number), "-R", REPO, "--json", "statusCheckRollup"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        rollup = (json.loads(proc.stdout or "{}").get("statusCheckRollup") or []) if proc.returncode == 0 else []
        last = [
            {"name": c.get("name") or c.get("context"), "status": c.get("status") or c.get("state"),
             "conclusion": c.get("conclusion") or c.get("state")}
            for c in rollup
        ]
        pending = [c for c in last if (c["status"] or "").upper() not in ("COMPLETED", "SUCCESS", "FAILURE", "ERROR")]
        bad = [c for c in last if (c["conclusion"] or "").upper() in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED")]
        if bad:
            return {"green": False, "checks": last, "failed": bad}
        if last and not pending:
            return {"green": True, "checks": last}
        time.sleep(20)
    return {"green": False, "checks": last, "failed": "TIMEOUT"}


def build(release_worktree: Path) -> int:
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    af = AntifragilityEngine(AF_DB)
    eng = SourceControlCapacityEngine(DB, antifragility=af)
    gh = GitHubRestAdapter()
    trail: Dict[str, Any] = {"mission_id": MISSION_ID, "started_at": now_iso()}

    # 1. Intention A0 -> mission persistante -> Issue First -> branche de travail
    trail["projection"] = eng.materialize_intent(
        INTENT_REF, SPEC_REF, MISSION_ID,
        "Acquérir la capacité permanente amadeus.shf.workspace_drift_radar", REPO,
        integration_target=TARGET, principal_target="main",
    )
    trail["issue_branch"] = eng.ensure_issue_and_branch(
        MISSION_ID, V6, BRANCH, base_ref=f"origin/{TARGET}", gh_adapter=gh,
    )

    # 2. Sélection d'une capacité AMF (santé live, fraîcheur bornée)
    snap = probe_amf_health_snapshot()
    route = enrich_routing_constraints("software", snap)
    trail["amf_route"] = route
    if not route.get("can_execute"):
        print(json.dumps({"ok": False, "error": "AMF_SOFTWARE_LANE_UNAVAILABLE", "route": route}, ensure_ascii=False))
        return 1

    # 3. Test de la capacité avant toute sauvegarde
    t = subprocess.run(_py("shf/tests/test_workspace_drift_radar.py"), cwd=str(V6), capture_output=True, text=True)
    trail["pre_commit_test"] = {"rc": t.returncode, "tail": (t.stderr or t.stdout)[-400:]}
    if t.returncode != 0:
        print(json.dumps({"ok": False, "error": "CAPABILITY_TEST_FAILED", "trail": trail}, ensure_ascii=False))
        return 1

    # 4. Changeset sous bail + garde anti-secrets -> COMMIT FIRST -> PUSH FIRST
    cs = eng.record_changeset(MISSION_ID, V6, worker_id="amadeus:gm-builder", files=FILES,
                              summary="workspace_drift_radar capability", base_ref=f"origin/{TARGET}")
    cs = eng.commit_and_publish(
        cs["changeset_id"],
        "feat(shf): GM-SHF-CAP-001 capability amadeus.shf.workspace_drift_radar (C0-C8 golden mission)\n\n"
        "Read-only drift radar across V6, AMF V3 and Codex-ChatGPT-Web worktrees + live AMF health.\n"
        "Engine fix: explicit fetch refspec for integration targets (narrow-refspec worktrees).\n\n"
        "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
        worker_id="amadeus:gm-builder",
    )
    trail["changeset"] = {k: cs.get(k) for k in ("changeset_id", "commit_sha", "tree_sha", "diff_sha256", "save_state", "remote_verified_sha")}
    if cs["save_state"] != "REMOTE_VERIFIED":
        print(json.dumps({"ok": False, "error": "NOT_REMOTE_VERIFIED", "trail": trail}, ensure_ascii=False, default=str))
        return 1

    # 5. PR FIRST (une seule PR, mise à jour si elle existe)
    pr = eng.ensure_or_update_pr(cs["changeset_id"], TARGET, gh_adapter=gh,
                                 title="GM-SHF-CAP-001 — capacité amadeus.shf.workspace_drift_radar")
    trail["pr"] = pr

    # 6. MERGE EARLY seulement si GitHub est vert, admissibilité recalculée à l'instant de la fusion
    checks = wait_for_green_checks(int(pr["pr_number"]))
    trail["github_checks"] = checks
    if not checks["green"]:
        print(json.dumps({"ok": False, "error": "PR_NOT_GREEN", "trail": trail}, ensure_ascii=False, default=str))
        return 1
    trail["integration"] = eng.integrate_changeset(cs["changeset_id"], TARGET, target_worktree=release_worktree)

    # 7. POST-MERGE VERIFY sur l'arbre réellement fusionné
    post = eng.verify_post_merge(
        release_worktree, TARGET,
        [_py("shf/tests/test_workspace_drift_radar.py"), _py("ontology/build.py", "--check"),
         _py("governance/tests/test_go_gate.py")],
        changeset_ids=[cs["changeset_id"]],
    )
    trail["post_merge"] = {"status": post["status"], "merged_sha": post["merged_sha"],
                           "results": [{"cmd": r["cmd"][1:], "rc": r["returncode"]} for r in post["results"]]}
    if post["status"] != "PASS":
        print(json.dumps({"ok": False, "error": "POST_MERGE_FAILED", "trail": trail}, ensure_ascii=False, default=str))
        return 1

    # 8. Leçon antifragile (régression testée) : l'écueil du refspec étroit découvert pendant la mission
    lesson = af.record_incident_repair(
        LESSON_ID, "git.narrow_fetch_refspec_stale_target", "shf.capacity_continuity",
        "Les worktrees d'Amd-PC ne suivent que main : fetch origin <release> laissait la cible distante périmée.",
        {"fix": "explicit +refs/heads/<target>:refs/remotes/origin/<target> refspec"},
        regression_test_id="shf/tests/test_workspace_drift_radar.py",
        regression_test_passed=True, receipt_sha256=sha256_hex(trail["post_merge"]),
    )
    af.promote_repair_to_catalog(lesson["lesson_id"])

    # 9. Capacité invocable (C6) — la reprise à froid (C7/C8) appartient à un autre processus
    cap = eng.register_acquired_capability(
        CAPABILITY_ID, "Workspace Drift Radar", REPO, "shf/capabilities/workspace_drift_radar.py",
        _py("-m", "shf.capabilities.workspace_drift_radar", "--no-fetch"),
        changeset_id=cs["changeset_id"], merged_sha=post["merged_sha"], post_merge_verified=True,
        cold_recovery_verified=False, invoke_cwd=release_worktree,
        metadata={"issue": trail["issue_branch"].get("issue_url"), "pr": pr.get("pr_url"), "lesson": LESSON_ID},
    )
    trail["capability_after_build"] = {k: cap[k] for k in ("maturity_level", "is_acquired", "status")}
    trail["finished_at"] = now_iso()
    trail["checkpoint"] = "BUILD_DONE_PROCESS_EXITS"
    receipt = {"schema": "aspace.shf.gm-cap-001.build.v1", "trail": trail}
    receipt["sha256"] = sha256_hex(receipt)
    (RECEIPTS / "gm-shf-cap-001-build.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(canonical_json({"ok": True, "maturity": cap["maturity_level"], "merged_sha": post["merged_sha"], "pr": pr.get("pr_url")}))
    return 0


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="shf.missions.gm_shf_cap_001")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--release-worktree", required=True)
    a = ap.parse_args(argv)
    return build(Path(a.release_worktree).resolve())


if __name__ == "__main__":
    sys.exit(main())
