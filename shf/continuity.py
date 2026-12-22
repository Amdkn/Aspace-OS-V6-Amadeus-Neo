"""Saga D — Continuity, Fencing Tokens, Exact Effects & W3C PROV Provenance.

Assimilates Cloudroom primitives (davidondrej/cloudroom @ 185ce79c2a037a8e25518a1d2b21258f31701e35)
into WorkGraph V6 ADR 0017 / ADR 0019 / ADR 0020 contracts.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class FencingTokenRejectedError(RuntimeError):
    """Raised when a stale worker attempts to write with an outdated fence_seq."""


class EffectUnknownBlockedError(RuntimeError):
    """Raised when code tries to resubmit an operation still in EFFECT_UNKNOWN."""


class MandateSpecMismatchError(RuntimeError):
    """Raised when a receipt or checkpoint mandate_rev / spec_rev does not match expected governance."""


class ProvenanceVerificationError(RuntimeError):
    """Raised when any authenticity or provenance counter-proof fails."""


DEFAULT_MANDATE_REV = "GENESIS-SHF-001-v1"
DEFAULT_SPEC_REV = "ADR-0034-v1"


def infer_provider_family(actor_id: str) -> str:
    low = (actor_id or "").lower()
    if any(x in low for x in ("gemini", "google", "antigravity")):
        return "google-gemini"
    if any(x in low for x in ("openai", "codex", "gpt")):
        return "openai"
    if any(x in low for x in ("claude", "anthropic")):
        return "anthropic"
    if "deepseek" in low:
        return "deepseek"
    if "qwen" in low:
        return "alibaba-qwen"
    if "system-one" in low:
        return "system-one-deterministic"
    return low.split(":", 1)[0] or "unknown"


def verify_receipt_authenticity(
    bundle: Dict[str, Any],
    expected_mandate_rev: str = DEFAULT_MANDATE_REV,
    expected_spec_rev: str = DEFAULT_SPEC_REV,
    artifact_paths: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Runs the 5 Council counter-proofs on a persisted receipt bundle."""
    receipt = bundle.get("receipt") or {}
    prov = bundle.get("prov") or {}
    # 1. mandate_rev match
    if receipt.get("mandate_rev") != expected_mandate_rev:
        raise MandateSpecMismatchError(
            f"MANDATE_REV_MISMATCH:got={receipt.get('mandate_rev')},expected={expected_mandate_rev}"
        )
    # 2. spec_rev match
    if receipt.get("spec_rev") != expected_spec_rev:
        raise MandateSpecMismatchError(
            f"SPEC_REV_MISMATCH:got={receipt.get('spec_rev')},expected={expected_spec_rev}"
        )
    # 3. provenance digest integrity
    prov_body = {k: v for k, v in prov.items() if k != "prov_sha256"}
    computed_prov = sha256_hex(prov_body)
    if not prov.get("prov_sha256") or prov["prov_sha256"] != computed_prov:
        raise ProvenanceVerificationError(
            f"PROVENANCE_TAMPERED:got={prov.get('prov_sha256')},computed={computed_prov}"
        )
    # 4. receipt payload artifact hash match (when provided)
    if artifact_paths:
        expected_hashes = (receipt.get("payload") or {}).get("artifact_hashes") or {}
        for label, fpath in artifact_paths.items():
            actual = hashlib.sha256(Path(fpath).read_bytes()).hexdigest()
            exp = expected_hashes.get(label)
            if not exp or actual != exp:
                raise ProvenanceVerificationError(f"ARTIFACT_HASH_MISMATCH:{label}")
    # 5. independent verifier provider check
    prod = str(receipt.get("produced_by") or "")
    ver = str(receipt.get("verified_by") or "")
    if ver and infer_provider_family(prod) == infer_provider_family(ver):
        raise ProvenanceVerificationError(
            f"SAME_PROVIDER_VERIFIER_REJECTED:prod={prod},ver={ver}"
        )
    return {
        "ok": True,
        "mandate_rev": expected_mandate_rev,
        "spec_rev": expected_spec_rev,
        "prov_sha256": computed_prov,
        "producer_family": infer_provider_family(prod),
        "verifier_family": infer_provider_family(ver) if ver else None,
    }


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: Any) -> str:
    raw = data if isinstance(data, str) else canonical_json(data)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_w3c_prov(
    mission_id: str,
    operation_id: str,
    actor_id: str,
    input_hashes: List[str],
    output_hash: str,
    activity_type: str = "shf:ExecuteOperation",
    derived_from: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds a minimal W3C PROV compatible JSON-LD provenance record."""
    ts = now_iso()
    prov_doc = {
        "@context": "http://www.w3.org/ns/prov#",
        "schema": "aspace.shf.prov.v1",
        "entity": {
            f"urn:aspace:artifact:{operation_id}": {
                "prov:type": "prov:Entity",
                "aspace:sha256": output_hash,
                "aspace:mission_id": mission_id,
            }
        },
        "activity": {
            f"urn:aspace:op:{operation_id}": {
                "prov:type": activity_type,
                "prov:startedAtTime": ts,
                "prov:endedAtTime": ts,
            }
        },
        "agent": {
            f"urn:aspace:agent:{actor_id}": {
                "prov:type": "prov:SoftwareAgent",
                "aspace:identity": actor_id,
            }
        },
        "wasGeneratedBy": {
            "prov:entity": f"urn:aspace:artifact:{operation_id}",
            "prov:activity": f"urn:aspace:op:{operation_id}",
        },
        "wasAssociatedWith": {
            "prov:activity": f"urn:aspace:op:{operation_id}",
            "prov:agent": f"urn:aspace:agent:{actor_id}",
        },
        "used": [
            {"prov:activity": f"urn:aspace:op:{operation_id}", "prov:entity": f"urn:aspace:sha256:{h}"}
            for h in input_hashes
        ],
    }
    if derived_from:
        prov_doc["wasDerivedFrom"] = {
            "prov:generatedEntity": f"urn:aspace:artifact:{operation_id}",
            "prov:usedEntity": f"urn:aspace:sha256:{derived_from}",
        }
    prov_doc["prov_sha256"] = sha256_hex(prov_doc)
    return prov_doc


class ContinuityStore:
    """SQLite durable state for leases, fencing, checkpoints, pre-effect intents, and receipts."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _con(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("pragma journal_mode=WAL")
        c.execute("pragma synchronous=FULL")
        c.execute("pragma busy_timeout=10000")
        return c

    def _init_db(self) -> None:
        with self._con() as c:
            c.executescript("""
            create table if not exists leases(
              resource_id text primary key,
              worker_id text not null,
              mission_id text not null,
              fence_seq integer not null,
              expires_at real not null,
              acquired_at text not null
            );
            create table if not exists fence_counters(
              resource_id text primary key,
              seq integer not null
            );
            create table if not exists checkpoints(
              mission_id text not null,
              step_index integer not null,
              step_id text not null,
              state text not null,
              payload_json text not null,
              sha256 text not null,
              worker_id text not null,
              fence_seq integer not null,
              created_at text not null,
              primary key(mission_id, step_id)
            );
            create table if not exists effect_intents(
              operation_id text primary key,
              mission_id text not null,
              conversation_key text not null,
              turn_fingerprint text not null,
              observed_state_json text not null,
              effect_state text not null,
              evidence_json text,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists receipts(
              receipt_id text primary key,
              mission_id text not null,
              operation_id text not null,
              produced_by text not null,
              verified_by text,
              receipt_json text not null,
              prov_json text not null,
              sha256 text not null,
              created_at text not null
            );
            """)

    def acquire_lease(self, resource_id: str, worker_id: str, mission_id: str, ttl_s: float = 30.0) -> int:
        now_t = time.time()
        with self._con() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("select * from leases where resource_id=?", (resource_id,)).fetchone()
            if row and float(row["expires_at"]) > now_t and row["worker_id"] != worker_id:
                raise FencingTokenRejectedError(
                    f"LEASE_HELD:{resource_id} held by {row['worker_id']} until {row['expires_at']:.1f}"
                )
            cnt = c.execute("select seq from fence_counters where resource_id=?", (resource_id,)).fetchone()
            next_seq = (int(cnt["seq"]) + 1) if cnt else 1
            c.execute(
                "insert into fence_counters(resource_id, seq) values(?,?) "
                "on conflict(resource_id) do update set seq=excluded.seq",
                (resource_id, next_seq),
            )
            c.execute(
                "insert or replace into leases(resource_id, worker_id, mission_id, fence_seq, expires_at, acquired_at) "
                "values(?,?,?,?,?,?)",
                (resource_id, worker_id, mission_id, next_seq, now_t + ttl_s, now_iso()),
            )
            c.commit()
            return next_seq

    def validate_fence(self, resource_id: str, worker_id: str, fence_seq: int) -> None:
        with self._con() as c:
            row = c.execute("select * from leases where resource_id=?", (resource_id,)).fetchone()
            if not row:
                raise FencingTokenRejectedError(f"NO_ACTIVE_LEASE:{resource_id}")
            if int(fence_seq) < int(row["fence_seq"]) or int(fence_seq) != int(row["fence_seq"]):
                raise FencingTokenRejectedError(
                    f"STALE_WORKER_FENCED:got={fence_seq},current={row['fence_seq']},holder={row['worker_id']}"
                )
            if row["worker_id"] != worker_id:
                raise FencingTokenRejectedError(
                    f"WORKER_MISMATCH:got={worker_id},holder={row['worker_id']}"
                )

    def detect_orphaned_workers(self, now_ts: Optional[float] = None) -> List[Dict[str, Any]]:
        t = now_ts if now_ts is not None else time.time()
        with self._con() as c:
            rows = c.execute("select * from leases where expires_at <= ?", (t,)).fetchall()
            return [dict(r) for r in rows]

    def reclaim_orphan_lease(self, resource_id: str, new_worker_id: str, mission_id: str, ttl_s: float = 30.0) -> int:
        return self.acquire_lease(resource_id, new_worker_id, mission_id, ttl_s=ttl_s)

    def release_lease(self, resource_id: str, worker_id: str, fence_seq: int) -> Dict[str, Any]:
        """Clean, fenced release: only the current holder with the current fence may release.

        The fence counter is kept, so a released (or later reclaimed) resource keeps
        rejecting the old worker's stale fence.
        """
        self.validate_fence(resource_id, worker_id, fence_seq)
        with self._con() as c:
            c.execute("BEGIN IMMEDIATE")
            cur = c.execute(
                "delete from leases where resource_id=? and worker_id=? and fence_seq=?",
                (resource_id, worker_id, int(fence_seq)),
            )
            c.commit()
        return {"resource_id": resource_id, "released_by": worker_id, "fence_seq": int(fence_seq), "released": cur.rowcount == 1}

    def save_checkpoint(
        self,
        resource_id: str,
        mission_id: str,
        step_index: int,
        step_id: str,
        state: str,
        payload: Dict[str, Any],
        worker_id: str,
        fence_seq: int,
    ) -> str:
        self.validate_fence(resource_id, worker_id, fence_seq)
        digest = sha256_hex(payload)
        with self._con() as c:
            c.execute(
                "insert or replace into checkpoints values(?,?,?,?,?,?,?,?,?)",
                (mission_id, step_index, step_id, state, canonical_json(payload), digest, worker_id, fence_seq, now_iso()),
            )
            c.commit()
        return digest

    def load_checkpoints(self, mission_id: str) -> List[Dict[str, Any]]:
        with self._con() as c:
            rows = c.execute(
                "select * from checkpoints where mission_id=? order by step_index asc",
                (mission_id,),
            ).fetchall()
            out = []
            for r in rows:
                payload = json.loads(r["payload_json"])
                computed = sha256_hex(payload)
                if computed != r["sha256"]:
                    raise RuntimeError(f"CHECKPOINT_CORRUPTED:{mission_id}/{r['step_id']}")
                out.append({
                    "mission_id": r["mission_id"],
                    "step_index": int(r["step_index"]),
                    "step_id": r["step_id"],
                    "state": r["state"],
                    "payload": payload,
                    "sha256": r["sha256"],
                    "worker_id": r["worker_id"],
                    "fence_seq": int(r["fence_seq"]),
                    "created_at": r["created_at"],
                })
            return out

    def record_pre_effect_intent(
        self,
        operation_id: str,
        mission_id: str,
        conversation_key: str,
        turn_fingerprint: str,
        observed_state: Dict[str, Any],
    ) -> Dict[str, Any]:
        with self._con() as c:
            existing = c.execute("select * from effect_intents where operation_id=?", (operation_id,)).fetchone()
            if existing:
                if existing["effect_state"] == "EFFECT_UNKNOWN":
                    raise EffectUnknownBlockedError(f"EFFECT_UNKNOWN_BLOCKS_RESUBMIT:{operation_id}")
                return dict(existing)
            ts = now_iso()
            c.execute(
                "insert into effect_intents values(?,?,?,?,?,?,?,?,?)",
                (
                    operation_id,
                    mission_id,
                    conversation_key,
                    turn_fingerprint,
                    canonical_json(observed_state),
                    "IN_FLIGHT",
                    None,
                    ts,
                    ts,
                ),
            )
            c.commit()
            return {"operation_id": operation_id, "effect_state": "IN_FLIGHT", "turn_fingerprint": turn_fingerprint}

    def mark_effect_state(self, operation_id: str, state: str, evidence: Optional[Dict[str, Any]] = None) -> None:
        if state not in {"IN_FLIGHT", "CONFIRMED", "ABSENT_PROVEN", "PARTIAL", "EFFECT_UNKNOWN"}:
            raise ValueError(f"INVALID_EFFECT_STATE:{state}")
        with self._con() as c:
            c.execute(
                "update effect_intents set effect_state=?, evidence_json=?, updated_at=? where operation_id=?",
                (state, canonical_json(evidence or {}), now_iso(), operation_id),
            )
            c.commit()

    def get_effect_intent(self, operation_id: str) -> Optional[Dict[str, Any]]:
        with self._con() as c:
            row = c.execute("select * from effect_intents where operation_id=?", (operation_id,)).fetchone()
            if not row:
                return None
            return {
                "operation_id": row["operation_id"],
                "mission_id": row["mission_id"],
                "conversation_key": row["conversation_key"],
                "turn_fingerprint": row["turn_fingerprint"],
                "observed_state": json.loads(row["observed_state_json"]),
                "effect_state": row["effect_state"],
                "evidence": json.loads(row["evidence_json"]) if row["evidence_json"] else None,
            }

    def persist_receipt(
        self,
        receipt_id: str,
        mission_id: str,
        operation_id: str,
        produced_by: str,
        payload: Dict[str, Any],
        input_hashes: List[str] | None = None,
        verified_by: Optional[str] = None,
        derived_from: Optional[str] = None,
        mandate_rev: str = DEFAULT_MANDATE_REV,
        spec_rev: str = DEFAULT_SPEC_REV,
    ) -> Dict[str, Any]:
        receipt = {
            "schema": "aspace.shf.receipt.v1",
            "receipt_id": receipt_id,
            "mission_id": mission_id,
            "operation_id": operation_id,
            "produced_by": produced_by,
            "verified_by": verified_by,
            "mandate_rev": mandate_rev,
            "spec_rev": spec_rev,
            "payload": payload,
            "created_at": now_iso(),
        }
        digest = sha256_hex(receipt)
        receipt["sha256"] = digest
        prov = build_w3c_prov(
            mission_id=mission_id,
            operation_id=operation_id,
            actor_id=produced_by,
            input_hashes=input_hashes or [],
            output_hash=digest,
            derived_from=derived_from,
        )
        with self._con() as c:
            c.execute(
                "insert or replace into receipts values(?,?,?,?,?,?,?,?,?)",
                (receipt_id, mission_id, operation_id, produced_by, verified_by, canonical_json(receipt), canonical_json(prov), digest, receipt["created_at"]),
            )
            c.commit()
        return {"receipt": receipt, "prov": prov, "sha256": digest}

    def get_receipt(self, receipt_id: str) -> Optional[Dict[str, Any]]:
        with self._con() as c:
            row = c.execute("select * from receipts where receipt_id=?", (receipt_id,)).fetchone()
            if not row:
                return None
            return {
                "receipt": json.loads(row["receipt_json"]),
                "prov": json.loads(row["prov_json"]),
                "sha256": row["sha256"],
            }
