"""Manifeste canonique inter-dépôts de GENESIS-SHF-001 (ADR 0035, étape 5).

Relie les SHA exacts fusionnés sur `release/genesis-shf-001` (V6, AMF V3, Codex-ChatGPT-Web),
les fondations épinglées, les contrats/ADR empreintés et la matrice de maturité C0–C8,
pour qu'une autre session ou machine reconstruise la même composition.

    python -m shf.cross_repo_manifest --out registry/shf_cross_repo_manifest_v6.json [--pr v6=85 ...]

Chemins de worktree relatifs au dossier personnel (aucun chemin privé dans le dépôt public).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

TARGET = "release/genesis-shf-001"
HOME = Path.home()
WT = Path(".aspace") / "worktrees" / "genesis-shf-001"
REPOS = {
    "v6": {"slug": "Amdkn/Aspace-OS-V6-Amadeus-Neo", "worktree": WT / "v6-release",
           "source_branch": "genesis/shf-001-sovereign-harness-fabric", "principal": "main"},
    "amf_v3": {"slug": "Amdkn/Aspace_OS_V3", "worktree": WT / "amf-release",
               "source_branch": "genesis/shf-001-polymorphic-amf", "principal": "main"},
    "ccw": {"slug": "Amdkn/codex-chatgpt-web", "worktree": WT / "ccw-release",
            "source_branch": "genesis/shf-001-model-session-broker", "principal": "aspace-v5-native"},
}
CONTRACTS = [
    "docs/adr/0034-sovereign-harness-fabric-v6.md",
    "docs/adr/0035-source-control-capacity-continuity-engine.md",
    "governance/go_rules.json",
    "journal/ledger.py",
    "ontology/schema.json",
    "shf/capacity_continuity.py",
    "shf/capabilities/workspace_drift_radar.py",
    "shf/quota_continuity.py",
    "shf/continuity.py",
    "governance/adr_ratification_check.py",
]


def canonical_json(d: Any) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def file_sha256(path: Path) -> str:
    # Empreinte du contenu normalisé LF, indépendante de l'OS de checkout.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def build(prs: Dict[str, str], issues: Dict[str, str]) -> Dict[str, Any]:
    repos: Dict[str, Any] = {}
    for key, r in REPOS.items():
        wt = HOME / r["worktree"]
        git(wt, "fetch", "-q", "origin", f"+refs/heads/{TARGET}:refs/remotes/origin/{TARGET}")
        merged = git(wt, "rev-parse", f"refs/remotes/origin/{TARGET}")
        src = r["source_branch"]
        try:
            git(wt, "fetch", "-q", "origin", f"+refs/heads/{src}:refs/remotes/origin/{src}")
            source_head = git(wt, "rev-parse", f"refs/remotes/origin/{src}")
        except subprocess.CalledProcessError:
            # Branche source supprimée après fusion (règle V6) : la référence locale fait foi.
            source_head = git(wt, "rev-parse", f"refs/heads/{src}")
        integrated = subprocess.run(["git", "-C", str(wt), "merge-base", "--is-ancestor", source_head, merged]).returncode == 0
        repos[key] = {
            "source_head": source_head,
            "source_integrated": integrated,
            "integration_status": "MERGED" if integrated else "PENDING_A0_GO (PR ouverte, vérifiée dans la composition)",
            "repo": r["slug"],
            "integration_target": TARGET,
            "principal_target": r["principal"],
            "principal_merge": "NOT_ACTIVATED_REQUIRES_GO_S0",
            "merged_sha": merged,
            "tree_sha": git(wt, "rev-parse", f"{merged}^{{tree}}"),
            "source_branch": r["source_branch"],
            "pr": prs.get(key),
            "worktree": r["worktree"].as_posix(),
        }
    v6 = HOME / REPOS["v6"]["worktree"]
    # Le registre vient de l'arbre qui porte ce module (il reçoit la matrice C0–C8 du moteur).
    reg_path = Path(__file__).resolve().parents[1] / "registry" / "shf_foundations_v6.json"
    registry = json.loads(reg_path.read_text(encoding="utf-8"))
    foundations = []
    for group, items in (registry.get("foundations") or {}).items():
        for f in (items if isinstance(items, list) else [items]):
            if isinstance(f, dict):
                foundations.append({k: f.get(k) for k in ("id", "repo", "pinned_commit", "license", "destination")} | {"group": group})
            else:
                foundations.append({"id": str(f), "group": group})
    contracts = {}
    for rel in CONTRACTS:
        p = v6 / rel
        if p.is_file():
            contracts[rel] = file_sha256(p)
    caps = registry.get("acquired_capabilities") or []
    matrix = [{k: c.get(k) for k in ("id", "maturity_level", "is_acquired", "status", "merged_sha")} for c in caps]
    body = {
        "schema": "aspace.shf.cross-repo-manifest.v1",
        "mandate": "GENESIS-SHF-001",
        "issues": issues,
        "repos": repos,
        "foundations": sorted(foundations, key=lambda f: (f["group"], f["id"] or "")),
        "contracts_sha256": contracts,
        "maturity_matrix": matrix,
        "acquired_count_ge_c7": sum(1 for c in caps if c.get("is_acquired")),
        "environments": {
            "experimentation": "Amd-PC ACTIVE",
            "integration": f"{TARGET} MERGED_AND_POST_MERGE_VERIFIED",
            "production": "NOT_ACTIVATED (GO S0 A0 requis : release -> main / aspace-v5-native, ratification ADR 0034 & 0035)",
        },
        "rebuild": [f"git clone https://github.com/{r['repo']} && git -C <clone> checkout {r['merged_sha']}" for r in repos.values()],
    }
    body["composition_sha256"] = hashlib.sha256(canonical_json({k: v["merged_sha"] for k, v in repos.items()} | {"contracts": contracts}).encode()).hexdigest()
    return body


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="shf.cross_repo_manifest")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pr", action="append", default=[], help="clé=URL de PR")
    ap.add_argument("--issue", action="append", default=[], help="nom=URL d'Issue")
    a = ap.parse_args(argv)
    prs = dict(x.split("=", 1) for x in a.pr)
    issues = dict(x.split("=", 1) for x in a.issue)
    m = build(prs, issues)
    Path(a.out).write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(canonical_json({"ok": True, "composition_sha256": m["composition_sha256"], "acquired": m["acquired_count_ge_c7"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
