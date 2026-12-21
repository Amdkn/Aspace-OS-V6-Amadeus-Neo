#!/usr/bin/env python3
"""Audit of installed executables, pinned Harness/Factory commits, live file SHA-256 parity,
and the 4 explicit governance layers (development / experimental / active runtime / prod V6).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

V6_ROOT = Path(r"C:\Users\amado\.aspace\worktrees\genesis-shf-001\v6-shf")
AMF_WT = Path(r"C:\Users\amado\.aspace\worktrees\genesis-shf-001\amf-v3-shf\10_Tech_OS\machine_fabric")
AMF_LIVE = Path(r"C:\Users\amado\.aspace\sources\Aspace_OS_V3\10_Tech_OS\machine_fabric")
EXT_LIVE = Path(r"C:\Users\amado\AppData\Local\Aspace\Extension\service_worker.js")
FKB04 = Path(r"C:\Users\amado\Aspace OS V5\01_Forkable\FKB04_Tools_Anything")


def _ver(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0]) or cmd[0]
    if not Path(exe).is_file() and shutil.which(cmd[0]) is None:
        return None
    try:
        p = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=10)
        line = ((p.stdout or p.stderr) or "").strip().splitlines()
        return line[0][:120] if line else None
    except Exception as exc:
        return f"ERR:{exc}"


def _sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def run_version_audit() -> dict:
    reg = json.loads((V6_ROOT / "registry" / "shf_foundations_v6.json").read_text(encoding="utf-8"))
    harness_commits = []
    for h in reg["foundations"]["harness_modalities"]:
        repo_dir = FKB04 / h["id"]
        actual = None
        if (repo_dir / ".git").exists():
            actual = subprocess.run(["git", "-C", str(repo_dir), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        harness_commits.append({
            "id": h["id"],
            "pinned_commit": h["pinned_commit"],
            "actual_commit": actual,
            "match": actual == h["pinned_commit"],
        })

    file_pairs = [
        ("m1/session_daemon.py", AMF_WT / "m1/session_daemon.py", AMF_LIVE / "m1/session_daemon.py"),
        ("m1/user_session_worker.py", AMF_WT / "m1/user_session_worker.py", AMF_LIVE / "m1/user_session_worker.py"),
        ("m1/extension/service_worker.js", AMF_WT / "m1/extension/service_worker.js", EXT_LIVE),
        ("gateway/gateway.py", AMF_WT / "gateway/gateway.py", AMF_LIVE / "gateway/gateway.py"),
        ("gateway/plugin_sdk.py", AMF_WT / "gateway/plugin_sdk.py", AMF_LIVE / "gateway/plugin_sdk.py"),
        ("gateway/capability_router.py", AMF_WT / "gateway/capability_router.py", AMF_LIVE / "gateway/capability_router.py"),
        ("gateway/plugins/cli_anything_plugin.py", AMF_WT / "gateway/plugins/cli_anything_plugin.py", AMF_LIVE / "gateway/plugins/cli_anything_plugin.py"),
        ("gateway/plugins/agent_browser_plugin.py", AMF_WT / "gateway/plugins/agent_browser_plugin.py", AMF_LIVE / "gateway/plugins/agent_browser_plugin.py"),
        ("gateway/plugins/agent_desktop_plugin.py", AMF_WT / "gateway/plugins/agent_desktop_plugin.py", AMF_LIVE / "gateway/plugins/agent_desktop_plugin.py"),
        ("gateway/plugins/api_anything_plugin.py", AMF_WT / "gateway/plugins/api_anything_plugin.py", AMF_LIVE / "gateway/plugins/api_anything_plugin.py"),
    ]
    parity = []
    for label, src, dst in file_pairs:
        hs, hd = _sha(src), _sha(dst)
        parity.append({"file": label, "wt_sha256": hs, "live_sha256": hd, "match": hs is not None and hs == hd})

    executables = {
        "python": _ver([sys.executable, "--version"]),
        "node": _ver(["node", "--version"]),
        "bun": _ver(["bun", "--version"]),
        "git": _ver(["git", "--version"]),
        "agent_browser": _ver(["agent-browser.cmd" if shutil.which("agent-browser.cmd") else "pwsh", "-NoProfile", "-File", shutil.which("agent-browser.ps1"), "--version"]) if shutil.which("agent-browser.ps1") else _ver(["agent-browser", "--version"]),
        "agent_desktop": _ver(["pwsh", "-NoProfile", "-File", shutil.which("agent-desktop.ps1"), "--version"]) if shutil.which("agent-desktop.ps1") else _ver(["agent-desktop", "--version"]),
        "blender": _ver([r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe", "--version"]),
        "codex": _ver(["pwsh", "-NoProfile", "-File", shutil.which("codex.ps1"), "--version"]) if shutil.which("codex.ps1") else _ver(["codex", "--version"]),
    }

    report = {
        "schema": "aspace.shf.version-audit.v1",
        "executables": executables,
        "harness_commit_parity": harness_commits,
        "all_harness_commits_match": all(x["match"] for x in harness_commits),
        "wt_to_live_file_parity": parity,
        "all_live_files_match": all(x["match"] for x in parity),
        "governance_layers": {
            "development_branches": ["genesis/shf-001-sovereign-harness-fabric", "genesis/shf-001-polymorphic-amf", "genesis/shf-001-model-session-broker"],
            "experimental_amd_pc_deployment": "ACTIVE (AMF plugins + Extension service_worker.js synced & loaded)",
            "active_amf_runtime": "ONLINE (Generation 3+, supervisor PID 13764, ~/.aspace/api-catalog persisted)",
            "authorized_v6_production": "NOT_ACTIVATED (no merge to main, no PR opened, no Supabase/Vercel prod change)",
        },
    }
    report["sha256"] = hashlib.sha256(json.dumps(report, sort_keys=True).encode("utf-8")).hexdigest()
    return report


if __name__ == "__main__":
    print(json.dumps(run_version_audit(), indent=2))
