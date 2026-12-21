"""Saga E — Council (Independent Multi-Family Review & Arbitration).

Assimilates chaseai-yt/council @ e254e9cb8c26b9974e1a835d37f5a91e75939c36:
- Enforces builder != reviewer (different model family / harness) per ADR 0012
- Blind review: reviewer never sees the builder's self-justification
- Real invocation over available local independent harnesses (codex CLI, FreeLLMAPI :31415, etc.)
- No simulated counter-expertise: explicitly fails or marks UNAVAILABLE if no independent reviewer exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen


@dataclass
class CouncilActor:
    actor_id: str
    family: str  # e.g., google-gemini, openai-codex, anthropic-claude, deepseek, qwen
    harness: str  # e.g., antigravity, codex-cli, freellmapi, claude-cli


class SameFamilyReviewError(RuntimeError):
    """Raised when a producer tries to grade its own work or use the same model family."""


def assert_independent_reviewer(builder: CouncilActor, reviewer: CouncilActor) -> None:
    if builder.actor_id == reviewer.actor_id:
        raise SameFamilyReviewError(f"SELF_REVIEW_FORBIDDEN:{builder.actor_id}")
    if builder.family.lower() == reviewer.family.lower():
        raise SameFamilyReviewError(
            f"SAME_FAMILY_REVIEW_FORBIDDEN:builder={builder.family},reviewer={reviewer.family}"
        )


def invoke_freellmapi_reviewer(
    prompt: str,
    model: str = "auto",
    base_url: str = "http://127.0.0.1:31415",
    timeout_s: float = 25.0,
) -> Dict[str, Any]:
    """Calls the local sovereign FreeLLMAPI gateway (:31415) for an independent blind review."""
    url = base_url.rstrip("/") + "/v1/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "You are an independent engineering reviewer (Council Contradictor). Give a concise, factual review in JSON keys: verdict (APPROVE|REVISE|REJECT), risks (list of short strings), checks (list of short strings)."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 500,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("FREELLMAPI_KEY") or "local-sovereign"
    headers["Authorization"] = f"Bearer {api_key}"
    req = Request(url, data=body, headers=headers, method="POST")
    with urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        actual_model = str(data.get("model") or model)
        return {"ok": True, "harness": "freellmapi", "model": actual_model, "raw_response": content}


def invoke_codex_cli_reviewer(prompt: str, cwd: Optional[str] = None, timeout_s: int = 45) -> Dict[str, Any]:
    """Calls local Codex CLI in read-only exec mode for real cross-family review."""
    codex_bin = shutil.which("codex.cmd") or shutil.which("codex.ps1") or shutil.which("codex")
    if not codex_bin:
        return {"ok": False, "error": "CODEX_CLI_NOT_FOUND"}
    if codex_bin.lower().endswith(".ps1"):
        cmd = ["pwsh", "-NoProfile", "-File", codex_bin, "exec", "--sandbox", "read-only", prompt]
    else:
        cmd = [codex_bin, "exec", "--sandbox", "read-only", prompt]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, cwd=cwd)
    return {
        "ok": proc.returncode == 0 and bool(proc.stdout.strip()),
        "harness": "codex-cli",
        "model": "openai-codex",
        "returncode": proc.returncode,
        "raw_response": (proc.stdout or "").strip()[:4000],
        "stderr_preview": (proc.stderr or "").strip()[:500],
    }


def _infer_family_from_model(model_name: str, fallback: str = "external-independent") -> str:
    low = (model_name or "").lower()
    if "claude" in low or "anthropic" in low:
        return "anthropic-claude"
    if "gpt" in low or "codex" in low or "openai" in low or low.startswith(("o1", "o3", "o4")):
        return "openai-gpt"
    if "gemini" in low or "google" in low:
        return "google-gemini"
    if "deepseek" in low:
        return "deepseek"
    if "qwen" in low:
        return "alibaba-qwen"
    if "llama" in low:
        return "meta-llama"
    return fallback


def run_council_review(
    builder: CouncilActor,
    artifact_summary: str,
    artifact_files: List[str],
    check_evidence: Dict[str, Any],
    preferred_reviewer: Optional[CouncilActor] = None,
    reviewer_fn=None,
) -> Dict[str, Any]:
    """Executes a real blind cross-family Council review. Never fabricates a review."""
    blind_prompt = (
        "BLIND COUNCIL REVIEW (no builder justification provided).\n"
        f"Files: {artifact_files}\n"
        f"Artifact summary: {artifact_summary}\n"
        f"Deterministic check results: {json.dumps(check_evidence, sort_keys=True)[:1500]}\n"
        "Respond strictly with concrete technical risks and verdict."
    )

    if reviewer_fn is not None:
        if not preferred_reviewer:
            raise SameFamilyReviewError("REVIEWER_IDENTITY_REQUIRED")
        assert_independent_reviewer(builder, preferred_reviewer)
        resp = reviewer_fn(blind_prompt)
        reviewer = preferred_reviewer
    else:
        resp = None
        reviewer = None
        # Attempt 1: local sovereign FreeLLMAPI gateway on a different family
        try:
            candidate_resp = invoke_freellmapi_reviewer(blind_prompt, model="auto", timeout_s=20.0)
            if candidate_resp.get("ok") and candidate_resp.get("raw_response"):
                fam = _infer_family_from_model(candidate_resp.get("model", ""), fallback="freellmapi-auto")
                cand_actor = CouncilActor(
                    actor_id=f"freellmapi:{candidate_resp.get('model', 'auto')}",
                    family=fam,
                    harness="freellmapi",
                )
                assert_independent_reviewer(builder, cand_actor)
                resp = candidate_resp
                reviewer = cand_actor
        except SameFamilyReviewError:
            pass
        except Exception as exc:
            last_err = f"freellmapi:{exc}"
        else:
            last_err = None

        # Attempt 2: Codex CLI (OpenAI family) when builder is not OpenAI
        if resp is None and builder.family.lower() not in {"openai-gpt", "openai-codex"}:
            try:
                codex_resp = invoke_codex_cli_reviewer(blind_prompt, timeout_s=45)
                if codex_resp.get("ok"):
                    cand_actor = CouncilActor(actor_id="codex-cli:exec", family="openai-codex", harness="codex-cli")
                    assert_independent_reviewer(builder, cand_actor)
                    resp = codex_resp
                    reviewer = cand_actor
                else:
                    last_err = f"codex-cli:{codex_resp.get('error') or codex_resp.get('returncode')}"
            except Exception as exc:
                last_err = f"codex-cli:{exc}"

        if resp is None or reviewer is None:
            return {
                "schema": "aspace.shf.council.v1",
                "status": "UNAVAILABLE",
                "simulated": False,
                "error": "NO_INDEPENDENT_REVIEWER_AVAILABLE",
                "detail": last_err if "last_err" in locals() else None,
            }

    digest = hashlib.sha256(
        json.dumps({"builder": builder.actor_id, "reviewer": reviewer.actor_id, "raw": resp.get("raw_response", "")}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return {
        "schema": "aspace.shf.council.v1",
        "status": "COMPLETED",
        "simulated": False,
        "independent": True,
        "blind_review": True,
        "builder": {"actor_id": builder.actor_id, "family": builder.family, "harness": builder.harness},
        "reviewer": {"actor_id": reviewer.actor_id, "family": reviewer.family, "harness": reviewer.harness, "model": resp.get("model")},
        "review_text": resp.get("raw_response", ""),
        "sha256": digest,
    }
