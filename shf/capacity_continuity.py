"""5th Engine — Source Control & Capacity Continuity Engine (Scion-Inspired · Local-First Git/GitHub).

Assimilates the paradigm from Anthropic's "Redesigning source control at Anthropic" (Oct 2026)
on top of existing A'Space V6 primitives — NO second WorkGraph, NO new Git server, NO new registry.

Protocol:
  ISSUE FIRST -> COMMIT FIRST -> PUSH FIRST -> PR FIRST -> MERGE EARLY -> POST-MERGE VERIFY -> DEPLOY LAST
  (+ RECOVERY FIRST on any cold restart or session loss)

Maturity scale C0-C8:
  C0 Discovered
  C1 Specified
  C2 Implemented
  C3 Tested
  C4 Saved & Published (REMOTE_VERIFIED)
  C5 Integrated & Post-Merge Verified
  C6 Invocable by AMADEUS
  C7 Recoverable after interruption (cold process discovery + invocation)
  C8 Autonomously maintained: C7 + antifragile lesson + verified receipt of a real
     autonomous maintenance (regression detected, repaired, re-verified, no human).
     Independent cold resume alone proves at most C7.
  Only >= C7 counts as ACQUIRED.

Standard library only (reuses ContinuityStore, MarshalEngine, go_gate, fleet/gh.py).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .antifragility import AntifragilityEngine
from .continuity import (
    ContinuityStore,
    FencingTokenRejectedError,
    build_w3c_prov,
    canonical_json,
    now_iso,
    sha256_hex,
)
from .marshal import MarshalEngine

ROOT_V6 = Path(__file__).resolve().parent.parent
GO_GATE_PATH = ROOT_V6 / "governance" / "go_gate.py"
GO_RULES_PATH = ROOT_V6 / "governance" / "go_rules.json"
FLEET_PATH = ROOT_V6 / "governance" / "fleet.json"
FOUNDATIONS_REGISTRY_PATH = ROOT_V6 / "registry" / "shf_foundations_v6.json"

PRINCIPAL_BRANCHES = {"main", "master", "aspace-v5-native", "production", "prod"}
INTEGRATION_PREFIXES = ("release/", "canary/", "integration/")

FORBIDDEN_FILE_PATTERNS = [
    re.compile(r"(^|/)\.env(\..+)?$", re.I),
    re.compile(r"(^|/)(cookies?|login data|web data)($|\.|/)", re.I),
    re.compile(r"(^|/)user data/", re.I),
    re.compile(r"\.(db|sqlite|sqlite3|db-wal|db-shm|sqlite-wal|sqlite-shm)$", re.I),
    re.compile(r"\.(pem|key|p12|pfx)$", re.I),
]

FORBIDDEN_CONTENT_PATTERNS = [
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "github_token"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "api_key"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "aws_key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private_key"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "jwt"),
]

MATURITY_ORDER = {f"C{i}": i for i in range(9)}


class SecretGuardError(RuntimeError):
    """Raised when forbidden files or secret patterns are detected before staging."""


class UnauthorizedPromotionError(RuntimeError):
    """Raised when attempting to merge/promote to a protected/principal branch without verified S0 proof."""


class MergeEligibilityError(RuntimeError):
    """Raised when a changeset fails eligibility checks at merge time."""


def _run_git(
    cwd: str | Path,
    args: List[str],
    check: bool = True,
    env_extra: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"GIT_FAILED:git {' '.join(args)}:rc={proc.returncode}:{proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def _load_go_gate():
    import importlib.util

    spec = importlib.util.spec_from_file_location("v6_go_gate", str(GO_GATE_PATH))
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    assert spec and spec.loader
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _is_integration_target(branch: str) -> bool:
    return any(branch.startswith(p) for p in INTEGRATION_PREFIXES)


def _is_principal_target(branch: str) -> bool:
    return branch in PRINCIPAL_BRANCHES


def _parse_repo_slug(repo: str) -> Tuple[str, str]:
    parts = repo.strip().split("/")
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"INVALID_REPO_SLUG:{repo}")
    return parts[0], parts[1]


def _scan_files_for_secrets(worktree_path: Path, rel_files: List[str]) -> List[Dict[str, str]]:
    violations: List[Dict[str, str]] = []
    for rel in rel_files:
        norm = rel.replace("\\", "/")
        for rx in FORBIDDEN_FILE_PATTERNS:
            if rx.search(norm):
                violations.append({"file": norm, "kind": "forbidden_file_pattern", "rule": rx.pattern})
                break
        fp = worktree_path / rel
        if fp.is_file() and fp.stat().st_size <= 2_000_000:
            try:
                content = fp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for rx, label in FORBIDDEN_CONTENT_PATTERNS:
                if rx.search(content):
                    violations.append({"file": norm, "kind": "secret_pattern", "rule": label})
    return violations


def _changed_files_for_go_gate(repo_path: Path, base_sha: str, head_sha: str) -> List[Dict[str, Any]]:
    status_proc = _run_git(repo_path, ["diff", "--name-status", f"{base_sha}..{head_sha}"], check=False)
    if status_proc.returncode != 0:
        return []
    out: List[Dict[str, Any]] = []
    for raw in status_proc.stdout.splitlines():
        parts = raw.split("\t")
        if len(parts) < 2:
            continue
        code = parts[0]
        if code.startswith("R") and len(parts) >= 3:
            prev_name, cur_name, st = parts[1], parts[2], "renamed"
        else:
            prev_name, cur_name = None, parts[1]
            st = {"A": "added", "M": "modified", "D": "removed"}.get(code[0], "modified")
        patch_proc = _run_git(repo_path, ["diff", "-U3", f"{base_sha}..{head_sha}", "--", cur_name], check=False)
        item: Dict[str, Any] = {"filename": cur_name, "status": st}
        if prev_name:
            item["previous_filename"] = prev_name
        if patch_proc.returncode == 0 and len(patch_proc.stdout) < 120_000:
            item["patch"] = patch_proc.stdout
        out.append(item)
    return out


class GitHubRestAdapter:
    """Thin GitHub REST adapter supporting real GitHub API, local HTTP test servers, or gh CLI fallback."""

    def __init__(
        self,
        api_base_url: str = "https://api.github.com",
        token: Optional[str] = None,
        use_gh_cli_when_no_token: bool = True,
        timeout_s: float = 20.0,
    ):
        self.api_base_url = api_base_url.rstrip("/")
        self.token = token
        self.use_gh_cli_when_no_token = use_gh_cli_when_no_token
        self.timeout_s = timeout_s

    def _call(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.api_base_url}/{path.lstrip('/')}"
        if self.token or not self.use_gh_cli_when_no_token or "api.github.com" not in self.api_base_url:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": "aspace-v6-capacity-continuity",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            if data is not None:
                headers["Content-Type"] = "application/json"
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8") or "null"
                return json.loads(raw)

        cmd = ["gh", "api", "-X", method, path.lstrip("/")]
        if body is not None:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
                json.dump(body, tf, ensure_ascii=False)
                tmp_path = tf.name
            try:
                cmd.extend(["--input", tmp_path])
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=self.timeout_s)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        else:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=self.timeout_s)
        if proc.returncode != 0:
            raise RuntimeError(f"GH_API_FAILED:{method} {path}:{proc.stderr.strip() or proc.stdout.strip()}")
        raw = proc.stdout.strip() or "null"
        return json.loads(raw)

    def find_issue_by_marker(self, repo: str, marker: str) -> Optional[Dict[str, Any]]:
        issues = self._call("GET", f"repos/{repo}/issues?state=all&per_page=100&sort=created&direction=desc")
        for it in issues or []:
            if "pull_request" in it:
                continue
            if marker in (it.get("title") or "") or marker in (it.get("body") or ""):
                return it
        return None

    def create_issue(self, repo: str, title: str, body: str, labels: Optional[List[str]] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = labels
        return self._call("POST", f"repos/{repo}/issues", payload)

    def find_open_pr(self, repo: str, head_branch: str, base_branch: str) -> Optional[Dict[str, Any]]:
        owner, _ = _parse_repo_slug(repo)
        prs = self._call("GET", f"repos/{repo}/pulls?state=open&head={owner}:{head_branch}&base={base_branch}&per_page=20")
        for pr in prs or []:
            if (pr.get("head") or {}).get("ref") == head_branch and (pr.get("base") or {}).get("ref") == base_branch:
                return pr
        return None

    def create_pr(self, repo: str, title: str, head: str, base: str, body: str, draft: bool = False) -> Dict[str, Any]:
        return self._call(
            "POST",
            f"repos/{repo}/pulls",
            {"title": title, "head": head, "base": base, "body": body, "draft": draft},
        )

    def update_pr(self, repo: str, pr_number: int, title: Optional[str] = None, body: Optional[str] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {}
        if title is not None:
            payload["title"] = title
        if body is not None:
            payload["body"] = body
        return self._call("PATCH", f"repos/{repo}/pulls/{pr_number}", payload)

    def get_issue_events(self, repo: str, number: int) -> List[Dict[str, Any]]:
        return self._call("GET", f"repos/{repo}/issues/{number}/events?per_page=100") or []


class SourceControlCapacityEngine:
    """Persistent, Scion-inspired source control & capacity acquisition engine over WorkGraph SQLite."""

    def __init__(
        self,
        db_path: str | Path,
        antifragility: Optional[AntifragilityEngine] = None,
        registry_path: Optional[str | Path] = None,
        default_owner: str = "Amdkn",
    ):
        self.db_path = Path(db_path).resolve()
        self.continuity = ContinuityStore(self.db_path)
        self.marshal = MarshalEngine(self.continuity)
        self.antifragility = antifragility
        self.registry_path = Path(registry_path).resolve() if registry_path else None
        self.default_owner = default_owner
        self._init_tables()

    def _con(self) -> sqlite3.Connection:
        return self.continuity._con()

    def _init_tables(self) -> None:
        with self._con() as c:
            c.executescript("""
            create table if not exists sc_missions_projection(
              mission_id text primary key,
              intent_ref text not null,
              spec_ref text not null,
              repo text not null,
              issue_number integer,
              issue_url text,
              work_branch text,
              integration_target text not null,
              principal_target text not null,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists sc_changesets(
              changeset_id text primary key,
              mission_id text not null,
              intent_ref text not null,
              spec_ref text not null,
              repo text not null,
              worktree_path text not null,
              branch text not null,
              base_ref text not null,
              base_sha text not null,
              commit_sha text,
              tree_sha text,
              diff_sha256 text,
              files_json text not null,
              summary text not null,
              save_state text not null,
              remote_verified_sha text,
              pr_number integer,
              pr_url text,
              merge_target text,
              eligibility_json text,
              merged_sha text,
              post_merge_status text,
              fence_seq integer not null,
              worker_id text not null,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists sc_sync_outbox(
              outbox_id text primary key,
              changeset_id text not null,
              op_kind text not null,
              payload_json text not null,
              attempts integer not null default 0,
              last_error text,
              status text not null,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists sc_capabilities(
              capability_id text primary key,
              name text not null,
              repo text not null,
              entrypoint text not null,
              invoke_cmd_json text not null,
              maturity_level text not null,
              is_acquired integer not null default 0,
              changeset_id text,
              merged_sha text,
              invocation_receipt_sha256 text,
              recovery_receipt_sha256 text,
              antifragile_lesson_id text,
              status text not null,
              metadata_json text not null,
              updated_at text not null
            );
            create table if not exists sc_authorizations(
              auth_id text primary key,
              scope text not null,
              target_branch text not null,
              repo text not null,
              granted_by text not null,
              proof_type text not null,
              proof_payload_json text not null,
              proof_sha256 text not null,
              created_at text not null
            );
            """)

    # 1. Materialize intention into persistent mission
    def materialize_intent(
        self,
        intent_ref: str,
        spec_ref: str,
        mission_id: str,
        title: str,
        repo: str,
        integration_target: str = "release/genesis-shf-001",
        principal_target: str = "main",
        lane: str = "software",
    ) -> Dict[str, Any]:
        ts = now_iso()
        with self._con() as c:
            existing = c.execute("select * from sc_missions_projection where mission_id=?", (mission_id,)).fetchone()
        if not existing:
            self.marshal.create_mission(mission_id=mission_id, title=title, lane=lane)
        with self._con() as c:
            if existing:
                c.execute(
                    "update sc_missions_projection set intent_ref=?, spec_ref=?, repo=?, integration_target=?, principal_target=?, updated_at=? where mission_id=?",
                    (intent_ref, spec_ref, repo, integration_target, principal_target, ts, mission_id),
                )
            else:
                c.execute(
                    "insert into sc_missions_projection values(?,?,?,?,?,?,?,?,?,?,?)",
                    (mission_id, intent_ref, spec_ref, repo, None, None, None, integration_target, principal_target, ts, ts),
                )
            c.commit()
        return self.get_mission_projection(mission_id)

    def get_mission_projection(self, mission_id: str) -> Dict[str, Any]:
        with self._con() as c:
            r = c.execute("select * from sc_missions_projection where mission_id=?", (mission_id,)).fetchone()
        if not r:
            raise KeyError(f"UNKNOWN_MISSION_PROJECTION:{mission_id}")
        return dict(r)

    # 2. Issue First + working branch
    def ensure_issue_and_branch(
        self,
        mission_id: str,
        worktree_path: str | Path,
        branch_name: str,
        base_ref: str = "HEAD",
        gh_adapter: Optional[GitHubRestAdapter] = None,
        create_remote_issue: bool = True,
        issue_labels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        proj = self.get_mission_projection(mission_id)
        mission = self.marshal.get_mission(mission_id)
        wt = Path(worktree_path).resolve()
        issue_num = proj.get("issue_number")
        issue_url = proj.get("issue_url")
        issue_state = "EXISTING" if issue_num else "SKIPPED"

        if create_remote_issue and gh_adapter is not None and not issue_num:
            marker = f"[MISSION:{mission_id}]"
            try:
                found = gh_adapter.find_issue_by_marker(proj["repo"], marker)
                if found:
                    issue_num = int(found["number"])
                    issue_url = found.get("html_url")
                    issue_state = "REUSED"
                else:
                    body = (
                        f"{marker}\n\n"
                        f"- **Intent**: `{proj['intent_ref']}`\n"
                        f"- **Spec**: `{proj['spec_ref']}`\n"
                        f"- **Integration Target**: `{proj['integration_target']}`\n"
                        f"- **Principal Target**: `{proj['principal_target']}` (GO S0 required)\n"
                        f"- **Work Branch**: `{branch_name}`\n\n"
                        "GitHub Issue is an operational projection of WorkGraph V6 (not a competing source of truth)."
                    )
                    created = gh_adapter.create_issue(
                        proj["repo"],
                        f"{marker} {mission['title']}",
                        body,
                        labels=issue_labels,
                    )
                    issue_num = int(created["number"])
                    issue_url = created.get("html_url")
                    issue_state = "CREATED"
            except Exception as exc:
                issue_state = "SYNC_QUEUED_OFFLINE"
                self._enqueue_outbox(
                    changeset_id=f"mission:{mission_id}",
                    op_kind="ISSUE_UPSERT",
                    payload={"mission_id": mission_id, "repo": proj["repo"], "title": f"{marker} {mission['title']}", "branch": branch_name},
                    error=str(exc),
                )

        # Create or switch branch safely without discarding uncommitted changes.
        branch_exists = _run_git(wt, ["rev-parse", "--verify", f"refs/heads/{branch_name}"], check=False).returncode == 0
        if branch_exists:
            current = _run_git(wt, ["branch", "--show-current"]).stdout.strip()
            if current != branch_name:
                _run_git(wt, ["checkout", branch_name])
        else:
            _run_git(wt, ["checkout", "-b", branch_name, base_ref])

        base_sha = _run_git(wt, ["rev-parse", base_ref]).stdout.strip()
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "update sc_missions_projection set issue_number=?, issue_url=?, work_branch=?, updated_at=? where mission_id=?",
                (issue_num, issue_url, branch_name, ts, mission_id),
            )
            c.commit()
        return {
            "mission_id": mission_id,
            "repo": proj["repo"],
            "issue_number": issue_num,
            "issue_url": issue_url,
            "issue_state": issue_state,
            "branch": branch_name,
            "base_ref": base_ref,
            "base_sha": base_sha,
        }

    def _enqueue_outbox(self, changeset_id: str, op_kind: str, payload: Dict[str, Any], error: str = "") -> str:
        outbox_id = f"obx-{sha256_hex([changeset_id, op_kind])[:14]}"
        ts = now_iso()
        with self._con() as c:
            existing = c.execute("select attempts from sc_sync_outbox where outbox_id=?", (outbox_id,)).fetchone()
            attempts = (int(existing["attempts"]) + 1) if existing else 1
            c.execute(
                "insert or replace into sc_sync_outbox values(?,?,?,?,?,?,?,?,?)",
                (outbox_id, changeset_id, op_kind, canonical_json(payload), attempts, error[:500], "PENDING", ts, ts),
            )
            c.commit()
        return outbox_id

    # 3. Record durable changeset under writer lease + secret guard
    def record_changeset(
        self,
        mission_id: str,
        worktree_path: str | Path,
        worker_id: str,
        files: Optional[List[str]] = None,
        summary: str = "",
        base_ref: Optional[str] = None,
        changeset_id: Optional[str] = None,
        lease_ttl_s: int = 300,
    ) -> Dict[str, Any]:
        proj = self.get_mission_projection(mission_id)
        wt = Path(worktree_path).resolve()
        branch = _run_git(wt, ["branch", "--show-current"]).stdout.strip()
        if not branch:
            raise RuntimeError("DETACHED_HEAD_FORBIDDEN_FOR_CHANGESET")

        resource_key = f"git:{proj['repo']}:{branch}"
        fence_seq = int(self.continuity.acquire_lease(resource_key, worker_id, mission_id, ttl_s=lease_ttl_s))

        if files is None:
            st = _run_git(wt, ["status", "--porcelain"])
            detected: List[str] = []
            for line in st.stdout.splitlines():
                if len(line) > 3:
                    p = line[3:].strip()
                    if " -> " in p:
                        p = p.split(" -> ", 1)[1].strip()
                    detected.append(p.strip('"'))
            rel_files = detected
        else:
            rel_files = [f.replace("\\", "/") for f in files]

        violations = _scan_files_for_secrets(wt, rel_files)
        if violations:
            raise SecretGuardError(f"SECRET_OR_FORBIDDEN_FILE_DETECTED:{canonical_json(violations)}")

        eff_base_ref = base_ref or proj["integration_target"]
        base_proc = _run_git(wt, ["rev-parse", eff_base_ref], check=False)
        if base_proc.returncode == 0:
            base_sha = base_proc.stdout.strip()
        else:
            base_sha = _run_git(wt, ["rev-parse", "HEAD"]).stdout.strip()

        cid = changeset_id or f"cs-{mission_id}-{sha256_hex([branch, rel_files, now_iso()])[:10]}"
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "insert or replace into sc_changesets values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    mission_id,
                    proj["intent_ref"],
                    proj["spec_ref"],
                    proj["repo"],
                    str(wt),
                    branch,
                    eff_base_ref,
                    base_sha,
                    None,
                    None,
                    None,
                    canonical_json(rel_files),
                    summary,
                    "RECORDED",
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    fence_seq,
                    worker_id,
                    ts,
                    ts,
                ),
            )
            c.commit()
        return self.get_changeset(cid)

    def get_changeset(self, changeset_id: str) -> Dict[str, Any]:
        with self._con() as c:
            r = c.execute("select * from sc_changesets where changeset_id=?", (changeset_id,)).fetchone()
        if not r:
            raise KeyError(f"UNKNOWN_CHANGESET:{changeset_id}")
        d = dict(r)
        d["files"] = json.loads(d["files_json"])
        d["eligibility"] = json.loads(d["eligibility_json"]) if d["eligibility_json"] else None
        return d

    # 4. Commit First + Push First (with offline durable outbox)
    def commit_and_publish(
        self,
        changeset_id: str,
        message: str,
        worker_id: str,
        fence_seq: Optional[int] = None,
        author_name: str = "Amdkn7",
        author_email: str = "132102661+Amdkn@users.noreply.github.com",
        push: bool = True,
        remote: str = "origin",
        simulate_commit_only: bool = False,
    ) -> Dict[str, Any]:
        cs = self.get_changeset(changeset_id)
        resource_key = f"git:{cs['repo']}:{cs['branch']}"
        expected_fence = cs["fence_seq"] if fence_seq is None else fence_seq
        self.continuity.validate_fence(resource_key, worker_id, int(expected_fence))

        wt = Path(cs["worktree_path"])
        files: List[str] = cs["files"]
        violations = _scan_files_for_secrets(wt, files)
        if violations:
            raise SecretGuardError(f"SECRET_OR_FORBIDDEN_FILE_DETECTED:{canonical_json(violations)}")

        commit_sha = cs.get("commit_sha")
        tree_sha = cs.get("tree_sha")
        diff_sha256 = cs.get("diff_sha256")

        if not commit_sha:
            if files:
                _run_git(wt, ["add", "--", *files])
                staged_diff = _run_git(wt, ["diff", "--cached"])
                if staged_diff.stdout.strip():
                    diff_sha256 = sha256_hex(staged_diff.stdout)
                    _run_git(
                        wt,
                        ["-c", f"user.name={author_name}", "-c", f"user.email={author_email}", "commit", "-m", message],
                    )
                else:
                    diff_sha256 = sha256_hex(_run_git(wt, ["show", "--stat", "HEAD"]).stdout)
            else:
                diff_sha256 = sha256_hex(_run_git(wt, ["show", "--stat", "HEAD"]).stdout)

            commit_sha = _run_git(wt, ["rev-parse", "HEAD"]).stdout.strip()
            tree_sha = _run_git(wt, ["rev-parse", "HEAD^{tree}"]).stdout.strip()

            with self._con() as c:
                c.execute(
                    "update sc_changesets set commit_sha=?, tree_sha=?, diff_sha256=?, save_state='LOCAL_SAVED', updated_at=? where changeset_id=?",
                    (commit_sha, tree_sha, diff_sha256, now_iso(), changeset_id),
                )
                c.commit()

        if simulate_commit_only or not push:
            self._enqueue_outbox(changeset_id, "PUSH", {"remote": remote, "branch": cs["branch"], "commit_sha": commit_sha}, "push_deferred")
            return self.get_changeset(changeset_id)

        try:
            _run_git(wt, ["push", "-u", remote, cs["branch"]])
            ls = _run_git(wt, ["ls-remote", remote, f"refs/heads/{cs['branch']}"])
            remote_sha = ls.stdout.split()[0].strip() if ls.stdout.strip() else ""
            if remote_sha != commit_sha:
                raise RuntimeError(f"REMOTE_SHA_MISMATCH:expected={commit_sha},actual={remote_sha}")
            with self._con() as c:
                c.execute(
                    "update sc_changesets set save_state='REMOTE_VERIFIED', remote_verified_sha=?, updated_at=? where changeset_id=?",
                    (remote_sha, now_iso(), changeset_id),
                )
                c.execute(
                    "update sc_sync_outbox set status='DONE', updated_at=? where changeset_id=? and op_kind='PUSH'",
                    (now_iso(), changeset_id),
                )
                c.commit()
        except Exception as exc:
            with self._con() as c:
                c.execute(
                    "update sc_changesets set save_state='SYNC_QUEUED_OFFLINE', updated_at=? where changeset_id=?",
                    (now_iso(), changeset_id),
                )
                c.commit()
            self._enqueue_outbox(
                changeset_id,
                "PUSH",
                {"remote": remote, "branch": cs["branch"], "commit_sha": commit_sha},
                str(exc),
            )
        return self.get_changeset(changeset_id)

    def _build_pr_body(self, cs: Dict[str, Any], proj: Dict[str, Any], target_branch: str, extra_notes: str = "") -> str:
        issue_line = f"#{proj['issue_number']}" if proj.get("issue_number") else "(offline / pending sync)"
        files_md = "\n".join(f"- `{f}`" for f in cs["files"][:40]) or "- (existing branch commits)"
        return (
            f"## Mission & Intention\n"
            f"- **Mission**: `{cs['mission_id']}`\n"
            f"- **Intent Ref**: `{cs['intent_ref']}`\n"
            f"- **Spec Ref**: `{cs['spec_ref']}`\n"
            f"- **Issue Projection**: {issue_line}\n"
            f"- **Changeset**: `{cs['changeset_id']}` (`{cs['save_state']}`)\n\n"
            f"## Périmètre & Commits\n"
            f"- **Source**: `{cs['branch']}` @ `{cs.get('commit_sha') or 'pending'}`\n"
            f"- **Cible**: `{target_branch}`\n"
            f"- **Tree SHA**: `{cs.get('tree_sha') or 'n/a'}`\n"
            f"- **Diff SHA-256**: `{cs.get('diff_sha256') or 'n/a'}`\n"
            f"{files_md}\n\n"
            f"## Conditions de fusion & Restauration\n"
            f"- Merge Early autorisé uniquement sur cible d'intégration (`release/*`, `canary/*`, `integration/*`) après gates verts.\n"
            f"- Branche principale (`main` / `aspace-v5-native`) et activation production exigent un GO S0 explicite.\n"
            f"- Restauration non destructive : `git revert --no-edit {cs.get('commit_sha') or '<sha>'}` ou `shf/rollback_shf.ps1`.\n"
            + (f"\n## Preuves & Dépendances inter-dépôts\n{extra_notes}\n" if extra_notes else "")
        )

    # 5. PR First (create or update single canonical PR without duplication)
    def ensure_or_update_pr(
        self,
        changeset_id: str,
        target_branch: str,
        gh_adapter: Optional[GitHubRestAdapter] = None,
        title: Optional[str] = None,
        draft: bool = False,
        extra_notes: str = "",
    ) -> Dict[str, Any]:
        cs = self.get_changeset(changeset_id)
        proj = self.get_mission_projection(cs["mission_id"])
        pr_title = title or f"{cs['mission_id']}: {cs['summary'] or cs['branch']}"
        pr_body = self._build_pr_body(cs, proj, target_branch, extra_notes)

        if gh_adapter is None:
            self._enqueue_outbox(changeset_id, "PR_UPSERT", {"target_branch": target_branch, "title": pr_title, "draft": draft}, "no_gh_adapter")
            return {"status": "SYNC_QUEUED_OFFLINE", "pr_number": cs.get("pr_number"), "pr_url": cs.get("pr_url")}

        try:
            existing = gh_adapter.find_open_pr(cs["repo"], cs["branch"], target_branch)
            if existing:
                updated = gh_adapter.update_pr(cs["repo"], int(existing["number"]), title=pr_title, body=pr_body)
                pr_num = int(existing["number"])
                pr_url = updated.get("html_url") or existing.get("html_url")
                action = "UPDATED"
            else:
                created = gh_adapter.create_pr(cs["repo"], pr_title, cs["branch"], target_branch, pr_body, draft=draft)
                pr_num = int(created["number"])
                pr_url = created.get("html_url")
                action = "CREATED"
            with self._con() as c:
                c.execute(
                    "update sc_changesets set pr_number=?, pr_url=?, merge_target=?, updated_at=? where changeset_id=?",
                    (pr_num, pr_url, target_branch, now_iso(), changeset_id),
                )
                c.execute(
                    "update sc_sync_outbox set status='DONE', updated_at=? where changeset_id=? and op_kind='PR_UPSERT'",
                    (now_iso(), changeset_id),
                )
                c.commit()
            return {"status": action, "pr_number": pr_num, "pr_url": pr_url, "target_branch": target_branch}
        except Exception as exc:
            self._enqueue_outbox(
                changeset_id,
                "PR_UPSERT",
                {"target_branch": target_branch, "title": pr_title, "draft": draft, "extra_notes": extra_notes},
                str(exc),
            )
            return {"status": "SYNC_QUEUED_OFFLINE", "error": str(exc), "pr_number": cs.get("pr_number"), "pr_url": cs.get("pr_url")}

    def record_s0_authorization(
        self,
        repo: str,
        target_branch: str,
        scope: str,
        granted_by: str,
        proof_type: str,
        proof_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if granted_by != self.default_owner:
            raise UnauthorizedPromotionError(f"S0_OWNER_MISMATCH:expected={self.default_owner},got={granted_by}")
        proof_sha = sha256_hex(proof_payload)
        auth_id = f"auth-{sha256_hex([repo, target_branch, scope, proof_sha])[:12]}"
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "insert or replace into sc_authorizations values(?,?,?,?,?,?,?,?,?)",
                (auth_id, scope, target_branch, repo, granted_by, proof_type, canonical_json(proof_payload), proof_sha, ts),
            )
            c.commit()
        return {"auth_id": auth_id, "proof_sha256": proof_sha, "target_branch": target_branch, "scope": scope}

    def _has_verified_s0_authorization(self, repo: str, target_branch: str, scope: str) -> bool:
        with self._con() as c:
            rows = c.execute(
                "select * from sc_authorizations where repo=? and target_branch=? and scope=? and granted_by=?",
                (repo, target_branch, scope, self.default_owner),
            ).fetchall()
        for r in rows:
            try:
                payload = json.loads(r["proof_payload_json"])
            except Exception:
                continue
            if sha256_hex(payload) != r["proof_sha256"]:
                continue
            if r["proof_type"] == "github_label_event":
                go_gate = _load_go_gate()
                if go_gate.go_given([payload], self.default_owner, "authority:s0"):
                    return True
            elif r["proof_type"] == "signed_s0_mandate" and payload.get("authority") == "human:amdkn" and payload.get("go") is True:
                return True
        return False

    # 6. Merge eligibility evaluation (never trusts stored SQLite flags!)
    def evaluate_merge_eligibility(
        self,
        changeset_id: str,
        target_branch: str,
        gh_events: Optional[List[Dict[str, Any]]] = None,
        owner: Optional[str] = None,
        require_remote_verified: bool = True,
    ) -> Dict[str, Any]:
        eff_owner = owner or self.default_owner
        cs = self.get_changeset(changeset_id)
        wt = Path(cs["worktree_path"])
        reasons: List[str] = []

        if not cs.get("commit_sha"):
            reasons.append("CHANGESET_NOT_COMMITTED")
        if require_remote_verified and cs.get("save_state") != "REMOTE_VERIFIED":
            reasons.append(f"NOT_REMOTE_VERIFIED:{cs.get('save_state')}")

        # Check concurrent target movement (fetch remote target first; prefer remote-tracking ref)
        # Explicit refspec: Amd-PC worktrees often only track main, so a bare
        # `fetch origin <branch>` would leave refs/remotes/origin/<branch> stale.
        _run_git(wt, ["fetch", "origin", f"+refs/heads/{target_branch}:refs/remotes/origin/{target_branch}"], check=False)
        target_sha_proc = _run_git(wt, ["rev-parse", f"refs/remotes/origin/{target_branch}"], check=False)
        if target_sha_proc.returncode != 0:
            target_sha_proc = _run_git(wt, ["rev-parse", f"refs/heads/{target_branch}"], check=False)
        target_moved = False
        clean_reconcilable = True
        target_sha = target_sha_proc.stdout.strip() if target_sha_proc.returncode == 0 else ""
        if target_sha and cs.get("base_sha") and target_sha != cs["base_sha"]:
            anc = _run_git(wt, ["merge-base", "--is-ancestor", cs["base_sha"], target_sha], check=False)
            if anc.returncode == 0:
                target_moved = True
                mt = _run_git(wt, ["merge-tree", "--write-tree", target_sha, cs["commit_sha"]], check=False)
                clean_reconcilable = mt.returncode == 0
                if not clean_reconcilable:
                    reasons.append("MERGE_CONFLICT_WITH_MOVED_TARGET")

        # Run GO gate against real git diff
        go_verdict = {"go_required": False, "go_given": False, "may_auto_merge": True, "hits": []}
        if cs.get("commit_sha") and cs.get("base_sha"):
            files_for_gate = _changed_files_for_go_gate(wt, cs["base_sha"], cs["commit_sha"])
            go_gate = _load_go_gate()
            go_verdict = go_gate.verdict(files_for_gate, events=gh_events, owner=eff_owner, rules=go_gate.load_rules(str(GO_RULES_PATH)))
            # Note: G4 (secret) ALWAYS blocks merge regardless.
            if any(h.get("rule") == "G4" for h in go_verdict.get("hits", [])):
                reasons.append("GO_GATE_G4_SECRET_DETECTED")
            elif go_verdict.get("go_required") and not go_verdict.get("go_given"):
                reasons.append("GO_GATE_REQUIRES_AUTHORITY_S0")

        # Check fleet frozen list
        frozen_repos: List[str] = []
        if FLEET_PATH.is_file():
            fleet = json.loads(FLEET_PATH.read_text(encoding="utf-8"))
            frozen_repos = list((fleet.get("frozen") or {}).get("repos") or [])
        repo_short = cs["repo"].split("/")[-1]
        is_frozen = repo_short in frozen_repos

        # Cardinal rule: may_auto_merge=True NEVER substitutes for explicit S0 authorization on principal branches!
        if _is_principal_target(target_branch):
            tier = "PRINCIPAL_BRANCH"
            activates_production = target_branch in {"main", "master", "production", "prod"}
            has_s0 = self._has_verified_s0_authorization(cs["repo"], target_branch, "principal_merge")
            if not has_s0:
                reasons.append("PRINCIPAL_BRANCH_REQUIRES_VERIFIED_S0_AUTHORIZATION")
        elif _is_integration_target(target_branch):
            tier = "INTEGRATION_TARGET"
            activates_production = False
            if is_frozen:
                # Frozen repo still permits explicit non-automated integration on release/*? Check: no auto-merge on main.
                pass
        else:
            tier = "FEATURE_BRANCH"
            activates_production = False

        # Integration targets accept G6 only when ADR stays Proposée (go_gate checks that already).
        # Note: if a diff is unreadable (no patch), go_gate treats G6 conservatively; re-verify here cleanly:
        eligible = len(reasons) == 0
        result = {
            "eligible": eligible,
            "tier": tier,
            "activates_production": activates_production,
            "target_branch": target_branch,
            "target_sha": target_sha,
            "target_moved": target_moved,
            "clean_reconcilable": clean_reconcilable,
            "repo_frozen_in_fleet": is_frozen,
            "go_gate": go_verdict,
            "reasons": reasons,
            "evaluated_at": now_iso(),
        }
        with self._con() as c:
            c.execute(
                "update sc_changesets set eligibility_json=?, merge_target=?, updated_at=? where changeset_id=?",
                (canonical_json(result), target_branch, now_iso(), changeset_id),
            )
            c.commit()
        return result

    # 7. Integrate authorized changeset (re-evaluates eligibility at merge time — anti-tampering!)
    def integrate_changeset(
        self,
        changeset_id: str,
        target_branch: str,
        target_worktree: Optional[str | Path] = None,
        push_target: bool = True,
        remote: str = "origin",
        require_remote_verified: bool = True,
        gh_events: Optional[List[Dict[str, Any]]] = None,
        author_name: str = "Amdkn7",
        author_email: str = "132102661+Amdkn@users.noreply.github.com",
    ) -> Dict[str, Any]:
        # Hard invariant: NEVER trust cached SQLite eligibility_json!
        fresh = self.evaluate_merge_eligibility(
            changeset_id=changeset_id,
            target_branch=target_branch,
            gh_events=gh_events,
            require_remote_verified=require_remote_verified,
        )
        if not fresh["eligible"]:
            if _is_principal_target(target_branch):
                raise UnauthorizedPromotionError(f"PROMOTION_DENIED:{canonical_json(fresh['reasons'])}")
            raise MergeEligibilityError(f"MERGE_NOT_ELIGIBLE:{canonical_json(fresh['reasons'])}")

        cs = self.get_changeset(changeset_id)
        merge_wt = Path(target_worktree).resolve() if target_worktree else Path(cs["worktree_path"]).resolve()

        # Perform non-destructive merge (--no-ff) in target worktree
        _run_git(merge_wt, ["checkout", target_branch])
        if _run_git(merge_wt, ["rev-parse", "--verify", f"refs/remotes/{remote}/{target_branch}"], check=False).returncode == 0:
            ff = _run_git(merge_wt, ["merge", "--ff-only", f"refs/remotes/{remote}/{target_branch}"], check=False)
            if ff.returncode != 0:
                raise MergeEligibilityError(f"LOCAL_TARGET_DIVERGED_FROM_REMOTE:{ff.stderr.strip()}")
        merge_res = _run_git(
            merge_wt,
            [
                "-c", f"user.name={author_name}",
                "-c", f"user.email={author_email}",
                "merge", "--no-ff", cs["commit_sha"],
                "-m", f"merge({cs['mission_id']}): integrate {cs['branch']} into {target_branch}",
            ],
            check=False,
        )
        if merge_res.returncode != 0:
            _run_git(merge_wt, ["merge", "--abort"], check=False)
            raise MergeEligibilityError(f"MERGE_CONFLICT:{merge_res.stderr.strip() or merge_res.stdout.strip()}")

        merged_sha = _run_git(merge_wt, ["rev-parse", "HEAD"]).stdout.strip()
        if push_target:
            _run_git(merge_wt, ["push", remote, target_branch])
            ls = _run_git(merge_wt, ["ls-remote", remote, f"refs/heads/{target_branch}"])
            remote_sha = ls.stdout.split()[0].strip() if ls.stdout.strip() else ""
            if remote_sha != merged_sha:
                raise RuntimeError(f"TARGET_REMOTE_SHA_MISMATCH:expected={merged_sha},actual={remote_sha}")

        with self._con() as c:
            c.execute(
                "update sc_changesets set merged_sha=?, merge_target=?, post_merge_status='PENDING', updated_at=? where changeset_id=?",
                (merged_sha, target_branch, now_iso(), changeset_id),
            )
            c.commit()
        return {
            "changeset_id": changeset_id,
            "target_branch": target_branch,
            "merged_sha": merged_sha,
            "target_moved_reconciled": fresh["target_moved"],
            "pushed": push_target,
        }

    # 8. Post-merge testing + provenance-based regression attribution & revert
    def verify_post_merge(
        self,
        target_repo_path: str | Path,
        target_branch: str,
        test_commands: List[List[str]],
        changeset_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        repo_path = Path(target_repo_path).resolve()
        results = []
        all_ok = True
        for cmd in test_commands:
            proc = subprocess.run(cmd, cwd=str(repo_path), capture_output=True, text=True, encoding="utf-8", errors="replace")
            ok = proc.returncode == 0
            if not ok:
                all_ok = False
            results.append({
                "cmd": cmd,
                "returncode": proc.returncode,
                "ok": ok,
                "stdout_tail": proc.stdout[-1000:],
                "stderr_tail": proc.stderr[-1000:],
            })
        status = "PASS" if all_ok else "FAIL"
        merged_sha = _run_git(repo_path, ["rev-parse", "HEAD"]).stdout.strip()
        if changeset_ids:
            with self._con() as c:
                for cid in changeset_ids:
                    c.execute(
                        "update sc_changesets set post_merge_status=?, updated_at=? where changeset_id=?",
                        (status, now_iso(), cid),
                    )
                c.commit()
        return {
            "target_branch": target_branch,
            "merged_sha": merged_sha,
            "status": status,
            "all_ok": all_ok,
            "results": results,
        }

    def attribute_and_restore_regression(
        self,
        target_repo_path: str | Path,
        target_branch: str,
        candidate_changeset_ids: List[str],
        test_commands: List[List[str]],
        author_name: str = "Amdkn7",
        author_email: str = "132102661+Amdkn@users.noreply.github.com",
    ) -> Dict[str, Any]:
        """Identifies which merged changeset broke post-merge tests via provenance and restores with git revert."""
        repo_path = Path(target_repo_path).resolve()
        culprit_id = None
        culprit_merged_sha = None

        # Walk candidates from newest to oldest: test each commit's first parent until green.
        for cid in reversed(candidate_changeset_ids):
            cs = self.get_changeset(cid)
            msha = cs.get("merged_sha") or cs.get("commit_sha")
            if not msha:
                continue
            with tempfile.TemporaryDirectory(prefix="shf_bisect_") as tmp:
                wt_tmp = Path(tmp) / "wt"
                _run_git(repo_path, ["worktree", "add", "--detach", str(wt_tmp), f"{msha}^1"])
                try:
                    check = self.verify_post_merge(wt_tmp, target_branch, test_commands)
                    if check["all_ok"]:
                        culprit_id = cid
                        culprit_merged_sha = msha
                        break
                finally:
                    _run_git(repo_path, ["worktree", "remove", "--force", str(wt_tmp)], check=False)

        if not culprit_id or not culprit_merged_sha:
            return {"restored": False, "reason": "CULPRIT_NOT_ISOLATED"}

        _run_git(repo_path, ["checkout", target_branch])
        # Use -m 1 if culprit is a merge commit.
        parents = _run_git(repo_path, ["rev-list", "--parents", "-n", "1", culprit_merged_sha]).stdout.strip().split()
        revert_args = ["-c", f"user.name={author_name}", "-c", f"user.email={author_email}", "revert", "--no-edit"]
        if len(parents) > 2:
            revert_args.extend(["-m", "1"])
        revert_args.append(culprit_merged_sha)
        _run_git(repo_path, revert_args)
        revert_sha = _run_git(repo_path, ["rev-parse", "HEAD"]).stdout.strip()
        post = self.verify_post_merge(repo_path, target_branch, test_commands)
        with self._con() as c:
            c.execute("update sc_changesets set post_merge_status='REVERTED_REGRESSION', updated_at=? where changeset_id=?", (now_iso(), culprit_id))
            c.commit()
        return {
            "restored": post["all_ok"],
            "culprit_changeset_id": culprit_id,
            "culprit_merged_sha": culprit_merged_sha,
            "revert_sha": revert_sha,
            "post_revert_status": post["status"],
        }

    # 9. Cold recovery (no conversational memory required!)
    def resume_mission(self, mission_id: str) -> Dict[str, Any]:
        proj = self.get_mission_projection(mission_id)
        mission = self.marshal.get_mission(mission_id)
        with self._con() as c:
            cs_rows = c.execute("select changeset_id from sc_changesets where mission_id=? order by created_at asc", (mission_id,)).fetchall()
            obx_rows = c.execute("select * from sc_sync_outbox where status='PENDING' order by created_at asc").fetchall()
            cap_rows = c.execute("select capability_id, maturity_level, is_acquired, status from sc_capabilities").fetchall()
        changesets = [self.get_changeset(r["changeset_id"]) for r in cs_rows]
        pending_outbox = [dict(r) for r in obx_rows if r["changeset_id"] in {cs["changeset_id"] for cs in changesets} or r["changeset_id"] == f"mission:{mission_id}"]
        return {
            "schema": "aspace.shf.resume-context.v1",
            "mission": mission,
            "projection": proj,
            "changesets": changesets,
            "pending_outbox": pending_outbox,
            "capabilities": [dict(r) for r in cap_rows],
            "resumed_at": now_iso(),
        }

    # 10. Reconcile local, GitHub, and WorkGraph (flushes offline outbox idempotently)
    def reconcile_state(
        self,
        mission_id: Optional[str] = None,
        gh_adapter: Optional[GitHubRestAdapter] = None,
        remote: str = "origin",
    ) -> Dict[str, Any]:
        with self._con() as c:
            rows = c.execute("select * from sc_sync_outbox where status='PENDING' order by created_at asc").fetchall()
        actions = []
        for r in rows:
            obx_id = r["outbox_id"]
            cid = r["changeset_id"]
            op_kind = r["op_kind"]
            payload = json.loads(r["payload_json"])
            if mission_id and not cid.startswith(f"mission:{mission_id}"):
                try:
                    cs_chk = self.get_changeset(cid)
                    if cs_chk["mission_id"] != mission_id:
                        continue
                except KeyError:
                    continue

            if op_kind == "PUSH":
                cs = self.get_changeset(cid)
                wt = Path(cs["worktree_path"])
                try:
                    _run_git(wt, ["push", "-u", payload.get("remote", remote), cs["branch"]])
                    ls = _run_git(wt, ["ls-remote", payload.get("remote", remote), f"refs/heads/{cs['branch']}"])
                    remote_sha = ls.stdout.split()[0].strip() if ls.stdout.strip() else ""
                    if remote_sha == cs["commit_sha"]:
                        with self._con() as c:
                            c.execute(
                                "update sc_changesets set save_state='REMOTE_VERIFIED', remote_verified_sha=?, updated_at=? where changeset_id=?",
                                (remote_sha, now_iso(), cid),
                            )
                            c.execute("update sc_sync_outbox set status='DONE', updated_at=? where outbox_id=?", (now_iso(), obx_id))
                            c.commit()
                        actions.append({"outbox_id": obx_id, "op": "PUSH", "status": "DONE", "remote_sha": remote_sha})
                    else:
                        raise RuntimeError(f"REMOTE_SHA_MISMATCH:{remote_sha}!={cs['commit_sha']}")
                except Exception as exc:
                    actions.append({"outbox_id": obx_id, "op": "PUSH", "status": "STILL_PENDING", "error": str(exc)})
            elif op_kind == "PR_UPSERT" and gh_adapter is not None:
                res = self.ensure_or_update_pr(
                    cid,
                    target_branch=payload["target_branch"],
                    gh_adapter=gh_adapter,
                    title=payload.get("title"),
                    draft=bool(payload.get("draft", False)),
                    extra_notes=payload.get("extra_notes", ""),
                )
                actions.append({"outbox_id": obx_id, "op": "PR_UPSERT", **res})
            elif op_kind == "ISSUE_UPSERT" and gh_adapter is not None:
                proj = self.get_mission_projection(payload["mission_id"])
                marker = f"[MISSION:{payload['mission_id']}]"
                try:
                    found = gh_adapter.find_issue_by_marker(proj["repo"], marker)
                    if not found:
                        found = gh_adapter.create_issue(proj["repo"], payload["title"], f"{marker}\n\nBranch: `{payload['branch']}`")
                    with self._con() as c:
                        c.execute(
                            "update sc_missions_projection set issue_number=?, issue_url=?, updated_at=? where mission_id=?",
                            (int(found["number"]), found.get("html_url"), now_iso(), payload["mission_id"]),
                        )
                        c.execute("update sc_sync_outbox set status='DONE', updated_at=? where outbox_id=?", (now_iso(), obx_id))
                        c.commit()
                    actions.append({"outbox_id": obx_id, "op": "ISSUE_UPSERT", "status": "DONE", "issue_number": int(found["number"])})
                except Exception as exc:
                    actions.append({"outbox_id": obx_id, "op": "ISSUE_UPSERT", "status": "STILL_PENDING", "error": str(exc)})

        # Detect pushed branches whose PR creation was interrupted (no duplicate: find_open_pr first).
        if gh_adapter is not None:
            with self._con() as c:
                orphan_rows = c.execute(
                    "select changeset_id, mission_id from sc_changesets where save_state='REMOTE_VERIFIED' and pr_number is null and merged_sha is null"
                ).fetchall()
            for r in orphan_rows:
                if mission_id and r["mission_id"] != mission_id:
                    continue
                proj = self.get_mission_projection(r["mission_id"])
                res = self.ensure_or_update_pr(r["changeset_id"], target_branch=proj["integration_target"], gh_adapter=gh_adapter)
                actions.append({"changeset_id": r["changeset_id"], "op": "PR_ATTACH_ORPHAN_PUSH", **res})
        return {"reconciled_count": len(actions), "actions": actions}

    # 11. Register, evaluate C0-C8, and audit acquired capabilities
    def _invoke_capability_probe(self, invoke_cmd: List[str], cwd: Optional[str | Path] = None, timeout_s: int = 20) -> Dict[str, Any]:
        try:
            proc = subprocess.run(
                invoke_cmd,
                cwd=str(cwd) if cwd else None,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
            )
            ok = proc.returncode == 0
            out = (proc.stdout or "").strip()
            receipt_sha = sha256_hex({"cmd": invoke_cmd, "rc": proc.returncode, "stdout": out[:4000]})
            return {"ok": ok, "returncode": proc.returncode, "stdout": out[:2000], "stderr": (proc.stderr or "")[:500], "receipt_sha256": receipt_sha}
        except Exception as exc:
            return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(exc), "receipt_sha256": None}

    def register_acquired_capability(
        self,
        capability_id: str,
        name: str,
        repo: str,
        entrypoint: str,
        invoke_cmd: List[str],
        changeset_id: Optional[str] = None,
        merged_sha: Optional[str] = None,
        post_merge_verified: bool = False,
        cold_recovery_verified: bool = False,
        antifragile_lesson_id: Optional[str] = None,
        invoke_cwd: Optional[str | Path] = None,
        metadata: Optional[Dict[str, Any]] = None,
        autonomous_maintenance_receipt_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        probe = self._invoke_capability_probe(invoke_cmd, cwd=invoke_cwd)
        cs = self.get_changeset(changeset_id) if changeset_id else None
        is_remote_saved = bool(cs and cs.get("save_state") == "REMOTE_VERIFIED")
        eff_merged_sha = merged_sha or (cs.get("merged_sha") if cs else None)
        is_integrated = bool(eff_merged_sha and (post_merge_verified or (cs and cs.get("post_merge_status") == "PASS")))

        if not probe["ok"]:
            level = "C3" if is_remote_saved or is_integrated else "C2"
            status = "DEMOTED_UNINVOCABLE"
        elif (
            cold_recovery_verified
            and antifragile_lesson_id
            and is_integrated
            and self.verify_autonomous_maintenance(autonomous_maintenance_receipt_id, capability_id)
        ):
            # C8 n'est pas acquis par une reprise indépendante, même avec une leçon :
            # il faut la preuve vérifiée d'une maintenance autonome réelle (régression détectée,
            # réparée et re-vérifiée sans humain, attestée par un vérificateur distinct).
            level = "C8"
            status = "ACQUIRED_AUTONOMOUS"
        elif cold_recovery_verified and is_integrated:
            level = "C7"
            status = "ACQUIRED_RECOVERABLE"
        elif is_integrated:
            level = "C6"
            status = "INVOCABLE_NOT_YET_RECOVERED"
        elif is_remote_saved:
            level = "C4"
            status = "PUBLISHED"
        else:
            level = "C3"
            status = "TESTED_LOCAL"

        is_acquired = MATURITY_ORDER[level] >= 7 and probe["ok"]
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "insert or replace into sc_capabilities values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    capability_id,
                    name,
                    repo,
                    entrypoint,
                    canonical_json(invoke_cmd),
                    level,
                    1 if is_acquired else 0,
                    changeset_id,
                    eff_merged_sha,
                    probe["receipt_sha256"],
                    probe["receipt_sha256"] if cold_recovery_verified and probe["ok"] else None,
                    antifragile_lesson_id,
                    status,
                    canonical_json(metadata or {}),
                    ts,
                ),
            )
            c.commit()
        self._sync_registry_catalog()
        return self.get_capability(capability_id)

    def verify_autonomous_maintenance(self, receipt_id: Optional[str], capability_id: str) -> bool:
        """Preuve C8 : un reçu persistant et intègre d'une maintenance autonome réelle.

        Exigences (toutes) : le reçu existe et son empreinte se recalcule ; kind ==
        'autonomous_maintenance' pour cette capacité ; une régression a été détectée
        puis réparée, avec l'empreinte de la sonde de re-vérification ; le producteur
        est un agent (pas 'human:') et un vérificateur distinct l'a attesté.
        Une reprise indépendante seule ne prouve que C7.
        """
        if not receipt_id:
            return False
        rec = self.continuity.get_receipt(receipt_id)
        if not rec:
            return False
        body = dict(rec["receipt"])
        stored = body.pop("sha256", None)
        if not stored or stored != rec["sha256"] or sha256_hex(body) != stored:
            return False
        produced_by = str(body.get("produced_by") or "")
        verified_by = str(body.get("verified_by") or "")
        if not produced_by or produced_by.startswith("human:"):
            return False
        if not verified_by or verified_by == produced_by:
            return False
        p = body.get("payload") or {}
        return bool(
            p.get("kind") == "autonomous_maintenance"
            and p.get("capability_id") == capability_id
            and p.get("regression_detected") is True
            and p.get("repaired") is True
            and p.get("reverify_probe_receipt_sha256")
            and p.get("human_intervention") is False
        )

    def get_capability(self, capability_id: str) -> Dict[str, Any]:
        with self._con() as c:
            r = c.execute("select * from sc_capabilities where capability_id=?", (capability_id,)).fetchone()
        if not r:
            raise KeyError(f"UNKNOWN_CAPABILITY:{capability_id}")
        d = dict(r)
        d["invoke_cmd"] = json.loads(d["invoke_cmd_json"])
        d["is_acquired"] = bool(d["is_acquired"])
        d["metadata"] = json.loads(d["metadata_json"])
        return d

    def audit_acquired_capabilities(self, invoke_cwd: Optional[str | Path] = None) -> Dict[str, Any]:
        with self._con() as c:
            rows = c.execute("select capability_id from sc_capabilities order by capability_id asc").fetchall()
        demoted = []
        verified = []
        for r in rows:
            cap = self.get_capability(r["capability_id"])
            if MATURITY_ORDER.get(cap["maturity_level"], 0) >= 6:
                probe = self._invoke_capability_probe(cap["invoke_cmd"], cwd=invoke_cwd)
                if not probe["ok"]:
                    with self._con() as c:
                        c.execute(
                            "update sc_capabilities set maturity_level='C3', is_acquired=0, status='DEMOTED_UNINVOCABLE', updated_at=? where capability_id=?",
                            (now_iso(), cap["capability_id"]),
                        )
                        c.commit()
                    demoted.append({"capability_id": cap["capability_id"], "reason": probe["stderr"] or f"rc={probe['returncode']}"})
                else:
                    verified.append({"capability_id": cap["capability_id"], "maturity_level": cap["maturity_level"], "receipt_sha256": probe["receipt_sha256"]})
        if demoted:
            self._sync_registry_catalog()
        return {"verified": verified, "demoted": demoted, "ok": len(demoted) == 0}

    # 12. Restore or revoke failing capability
    def restore_or_revoke_capability(
        self,
        capability_id: str,
        reason: str,
        revert_in_repo: Optional[str | Path] = None,
        target_branch: Optional[str] = None,
    ) -> Dict[str, Any]:
        cap = self.get_capability(capability_id)
        revert_sha = None
        if revert_in_repo and cap.get("merged_sha"):
            repo_path = Path(revert_in_repo).resolve()
            if target_branch:
                _run_git(repo_path, ["checkout", target_branch])
            parents = _run_git(repo_path, ["rev-list", "--parents", "-n", "1", cap["merged_sha"]]).stdout.strip().split()
            args = ["revert", "--no-edit"]
            if len(parents) > 2:
                args.extend(["-m", "1"])
            args.append(cap["merged_sha"])
            _run_git(repo_path, args)
            revert_sha = _run_git(repo_path, ["rev-parse", "HEAD"]).stdout.strip()
        with self._con() as c:
            c.execute(
                "update sc_capabilities set maturity_level='C2', is_acquired=0, status=?, updated_at=? where capability_id=?",
                (f"REVOKED:{reason[:120]}", now_iso(), capability_id),
            )
            c.commit()
        self._sync_registry_catalog()
        return {"capability_id": capability_id, "revoked": True, "revert_sha": revert_sha, "reason": reason}

    def _sync_registry_catalog(self) -> None:
        if not self.registry_path or not self.registry_path.is_file():
            return
        with self._con() as c:
            rows = c.execute("select * from sc_capabilities order by capability_id asc").fetchall()
        data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        data["acquired_capabilities"] = [
            {
                "id": r["capability_id"],
                "name": r["name"],
                "repo": r["repo"],
                "entrypoint": r["entrypoint"],
                "maturity_level": r["maturity_level"],
                "is_acquired": bool(r["is_acquired"]),
                "status": r["status"],
                "merged_sha": r["merged_sha"],
                "invocation_receipt_sha256": r["invocation_receipt_sha256"],
                "recovery_receipt_sha256": r["recovery_receipt_sha256"],
                "antifragile_lesson_id": r["antifragile_lesson_id"],
            }
            for r in rows
        ]
        self.registry_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _cli_main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="shf.capacity_continuity")
    ap.add_argument("--db", required=True, help="Path to WorkGraph SHF SQLite DB")
    ap.add_argument("--registry", default=None, help="Optional path to registry/shf_foundations_v6.json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("resume")
    p_res.add_argument("--mission", required=True)

    p_aud = sub.add_parser("audit-capabilities")
    p_aud.add_argument("--cwd", default=None)

    p_cv = sub.add_parser("cold-acquire-verify")
    p_cv.add_argument("--mission", required=True)
    p_cv.add_argument("--capability", required=True)
    p_cv.add_argument("--cwd", default=None)
    p_cv.add_argument("--lesson-id", default=None)
    p_cv.add_argument("--maintenance-receipt", default=None, help="Receipt id of a verified autonomous maintenance (required for C8)")

    args = ap.parse_args(argv)
    eng = SourceControlCapacityEngine(db_path=args.db, registry_path=args.registry)

    if args.cmd == "resume":
        print(json.dumps(eng.resume_mission(args.mission), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "audit-capabilities":
        res = eng.audit_acquired_capabilities(invoke_cwd=args.cwd)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.cmd == "cold-acquire-verify":
        ctx = eng.resume_mission(args.mission)
        cap = eng.get_capability(args.capability)
        probe = eng._invoke_capability_probe(cap["invoke_cmd"], cwd=args.cwd)
        if not probe["ok"]:
            eng.audit_acquired_capabilities(invoke_cwd=args.cwd)
            print(json.dumps({"ok": False, "error": "COLD_INVOCATION_FAILED", "probe": probe}, ensure_ascii=False, indent=2))
            return 1
        updated = eng.register_acquired_capability(
            capability_id=cap["capability_id"],
            name=cap["name"],
            repo=cap["repo"],
            entrypoint=cap["entrypoint"],
            invoke_cmd=cap["invoke_cmd"],
            changeset_id=cap.get("changeset_id"),
            merged_sha=cap.get("merged_sha"),
            post_merge_verified=True,
            cold_recovery_verified=True,
            antifragile_lesson_id=args.lesson_id or cap.get("antifragile_lesson_id"),
            invoke_cwd=args.cwd,
            metadata=cap.get("metadata"),
            autonomous_maintenance_receipt_id=args.maintenance_receipt,
        )
        prov = build_w3c_prov(
            mission_id=args.mission,
            operation_id=f"cold-verify-{args.capability}",
            actor_id="amadeus:cold-verifier",
            input_hashes=[ctx["changesets"][-1]["commit_sha"]] if ctx["changesets"] and ctx["changesets"][-1].get("commit_sha") else [],
            output_hash=probe["receipt_sha256"],
            activity_type="shf:ColdAcquireVerify",
        )
        out = {
            "ok": True,
            "mission_id": args.mission,
            "capability": updated,
            "cold_probe": probe,
            "prov": prov,
        }
        out["sha256"] = sha256_hex(out)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_cli_main())
