"""Capacité `amadeus.shf.workspace_drift_radar` — Golden Mission GM-SHF-CAP-001 (ADR 0035).

Radar de dérive des espaces de travail d'AMADEUS NEO : pour chaque dépôt de la
composition inter-dépôts (V6, AMF V3, Codex-ChatGPT-Web), il compare l'état local
(branche, HEAD, fichiers non commités, commits non poussés) à la cible d'intégration
distante, et il croise la santé live des backends AMF (fraîcheur bornée).

Il détecte ainsi toute capacité laissée dans un worktree, une branche oubliée ou
une session : exactement la dette que le 5e moteur interdit.

Bibliothèque standard Python uniquement. Lecture seule : aucune écriture Git.

    python -m shf.capabilities.workspace_drift_radar [--manifest PATH] [--repo NAME=PATH ...]
                                                     [--target BRANCH] [--no-fetch] [--no-amf]
                                                     [--strict]

Code retour : 0 si le radar a tourné (dérive éventuelle décrite dans la sortie),
1 avec --strict si une dérive bloquante est trouvée, 2 si l'entrée est invalide.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

CAPABILITY_ID = "amadeus.shf.workspace_drift_radar"
SCHEMA = "aspace.shf.workspace-drift-radar.v1"
DEFAULT_TARGET = "release/genesis-shf-001"
DEFAULT_WORKTREES = Path.home() / ".aspace" / "worktrees" / "genesis-shf-001"
DEFAULT_REPOS = {"v6": "v6-shf", "amf_v3": "amf-v3-shf", "ccw": "ccw-shf"}
V6_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = V6_ROOT / "registry" / "shf_cross_repo_manifest_v6.json"


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def _git(repo: Path, args: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def inspect_repo(name: str, path: Path, target: str, fetch: bool = True) -> Dict[str, Any]:
    """Décrit l'écart entre un worktree local et sa cible d'intégration distante."""
    if not (path / ".git").exists():
        return {"name": name, "path_exists": path.exists(), "status": "MISSING_WORKTREE", "blocking": True}
    if fetch:
        # Refspec explicite : les worktrees d'Amd-PC ne suivent souvent que main.
        _git(path, ["fetch", "--quiet", "origin", f"+refs/heads/{target}:refs/remotes/origin/{target}"])
    branch = _git(path, ["branch", "--show-current"]).stdout.strip()
    head = _git(path, ["rev-parse", "HEAD"]).stdout.strip()
    dirty = [ln for ln in _git(path, ["status", "--porcelain"]).stdout.splitlines() if ln.strip()]
    remote_url = _git(path, ["remote", "get-url", "origin"]).stdout.strip()
    tgt = _git(path, ["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{target}"])
    target_sha = tgt.stdout.strip() if tgt.returncode == 0 else ""

    unpushed: List[str] = []
    upstream = _git(path, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
    if upstream.returncode == 0:
        unpushed = _git(path, ["rev-list", "@{u}..HEAD"]).stdout.split()
    else:
        unpushed = _git(path, ["rev-list", "HEAD", "--not", "--remotes=origin"]).stdout.split()

    not_integrated: List[str] = []
    if target_sha:
        not_integrated = _git(path, ["rev-list", f"{target_sha}..HEAD"]).stdout.split()

    findings: List[str] = []
    if not target_sha:
        findings.append("TARGET_BRANCH_ABSENT")
    if dirty:
        findings.append("UNCOMMITTED_CHANGES")
    if unpushed:
        findings.append("UNPUSHED_COMMITS")
    if not_integrated:
        findings.append("NOT_INTEGRATED_IN_TARGET")
    blocking = bool({"TARGET_BRANCH_ABSENT", "UNCOMMITTED_CHANGES", "UNPUSHED_COMMITS"} & set(findings))
    return {
        "name": name,
        "remote": remote_url.replace(".git", ""),
        "branch": branch,
        "head": head,
        "target": target,
        "target_sha": target_sha,
        "dirty_count": len(dirty),
        "unpushed_count": len(unpushed),
        "not_integrated_count": len(not_integrated),
        "findings": findings,
        "status": "DRIFT" if findings else "ALIGNED",
        "blocking": blocking,
    }


def inspect_amf(
    probe: Optional[Callable[[], Dict[str, Any]]] = None,
    max_health_age_ms: int = 5000,
) -> Dict[str, Any]:
    """Santé live des backends AMF, rejetée si l'instantané est trop ancien."""
    if probe is None:
        sys.path.insert(0, str(V6_ROOT))
        from shf.amf_neo_bridge import probe_amf_health_snapshot

        probe = probe_amf_health_snapshot
    snap = probe()
    captured = snap.get("captured_at_ms")
    has_ts = isinstance(captured, (int, float)) and not isinstance(captured, bool)
    age_ms = int(time.time() * 1000) - int(captured) if has_ts else None
    backends = {
        k: {
            "aggregate": v.get("aggregate", "UNKNOWN"),
            "capabilities": dict(sorted((v.get("capabilities") or {}).items())),
        }
        for k, v in sorted((snap.get("backends") or {}).items())
    }
    offline = sorted(k for k, v in backends.items() if v["aggregate"] != "ONLINE")
    findings = []
    if not backends:
        findings.append("AMF_RUNTIME_NOT_DECLARED")
    if offline:
        findings.append("AMF_BACKEND_OFFLINE")
    if age_ms is None:
        findings.append("AMF_HEALTH_TIMESTAMP_MISSING")
    elif age_ms < -1000:
        findings.append("AMF_HEALTH_FROM_FUTURE")
    elif age_ms > max_health_age_ms:
        findings.append("AMF_HEALTH_STALE")
    return {
        "backends": backends,
        "offline": offline,
        "browser_available": bool(snap.get("browser_available")),
        "software_available": bool(snap.get("software_available")),
        "fresh": age_ms is not None and -1000 <= age_ms <= max_health_age_ms,
        "findings": findings,
        "status": "HEALTHY" if not findings else "DEGRADED",
    }


def load_repos(manifest: Optional[Path], overrides: List[str]) -> Dict[str, Path]:
    repos: Dict[str, Path] = {}
    if manifest and manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for key, entry in (data.get("repos") or {}).items():
            wt = entry.get("worktree")
            if wt:
                repos[key] = (Path.home() / wt).resolve() if not Path(wt).is_absolute() else Path(wt)
    if not repos:
        repos = {k: DEFAULT_WORKTREES / v for k, v in DEFAULT_REPOS.items()}
    for item in overrides:
        if "=" not in item:
            raise ValueError(f"--repo attend NOM=CHEMIN, reçu: {item}")
        k, v = item.split("=", 1)
        repos[k] = Path(v)
    return dict(sorted(repos.items()))


def scan(
    repos: Dict[str, Path],
    target: str = DEFAULT_TARGET,
    fetch: bool = True,
    amf: bool = True,
    amf_probe: Optional[Callable[[], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    repo_reports = [inspect_repo(k, p, target, fetch=fetch) for k, p in repos.items()]
    amf_report = inspect_amf(amf_probe) if amf else {"status": "SKIPPED", "findings": []}
    drift = sorted(f"{r['name']}:{f}" for r in repo_reports for f in r.get("findings", []))
    drift += sorted(f"amf:{f}" for f in amf_report.get("findings", []))
    blocking = any(r.get("blocking") for r in repo_reports) or "AMF_BACKEND_OFFLINE" in amf_report.get("findings", [])
    body = {
        "schema": SCHEMA,
        "capability": CAPABILITY_ID,
        "target": target,
        "repos": repo_reports,
        "amf": amf_report,
        "drift": drift,
        "blocking_drift": blocking,
        "verdict": "ALIGNED" if not drift else ("BLOCKING_DRIFT" if blocking else "DRIFT"),
    }
    # Empreinte déterministe : même composition et même santé => même empreinte (sans horodatage).
    body["fingerprint_sha256"] = sha256_hex(body)
    body["captured_at_ms"] = int(time.time() * 1000)
    return body


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="shf.capabilities.workspace_drift_radar", description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--repo", action="append", default=[], help="NOM=CHEMIN d'un worktree (répétable)")
    ap.add_argument("--target", default=DEFAULT_TARGET)
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--no-amf", action="store_true")
    ap.add_argument("--strict", action="store_true", help="code retour 1 si dérive bloquante")
    a = ap.parse_args(argv)
    try:
        repos = load_repos(Path(a.manifest) if a.manifest else None, a.repo)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    report = scan(repos, target=a.target, fetch=not a.no_fetch, amf=not a.no_amf)
    report["ok"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if (a.strict and report["blocking_drift"]) else 0


if __name__ == "__main__":
    sys.exit(main())
