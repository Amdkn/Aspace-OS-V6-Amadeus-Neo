"""Saga E — Marshal Event-Driven Mission Engine (WorkGraph V6 ADR 0020).

Assimilates ski043/marshal-factory-v2 @ 641b310ada40535c1968960d925a7ab44d2f217a:
- Official WorkGraph V6 mission states ONLY (ADR 0020)
- Parallel independent execution lanes (a browser lane failure never blocks CLI/Continuity lanes)
- Bounded retries, orphan reclamation, reconciliation
- Hard rule: pr_opened NEVER closes a mission; COMMITTED requires a verified receipt with produced_by != verified_by.
"""

from __future__ import annotations

import concurrent.futures
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .continuity import ContinuityStore, canonical_json, now_iso, sha256_hex

VALID_MISSION_STATES = {
    "QUEUED",
    "RUNNING",
    "VERIFYING",
    "REPAIRING",
    "WAITING_EVENT",
    "BLOCKED_AUTH",
    "BLOCKED_HUMAN",
    "BLOCKED_QUOTA",
    "FAILED",
    "COMMITTED",
    "CANCELLED",
}


class MarshalEngine:
    """Event-driven mission orchestrator over ContinuityStore & WorkGraph V6 states."""

    def __init__(self, continuity: ContinuityStore):
        self.continuity = continuity
        self._init_tables()

    def _con(self) -> sqlite3.Connection:
        return self.continuity._con()

    def _init_tables(self) -> None:
        with self._con() as c:
            c.executescript("""
            create table if not exists missions(
              mission_id text primary key,
              title text not null,
              lane text not null,
              state text not null,
              depends_on_json text not null,
              pr_opened integer not null default 0,
              attempts integer not null default 0,
              max_attempts integer not null default 3,
              produced_by text,
              verified_by text,
              receipt_id text,
              last_error text,
              created_at text not null,
              updated_at text not null
            );
            create table if not exists mission_events(
              event_id integer primary key autoincrement,
              mission_id text not null,
              event_type text not null,
              payload_json text not null,
              created_at text not null
            );
            """)

    def create_mission(
        self,
        mission_id: str,
        title: str,
        lane: str = "software",
        depends_on: Optional[List[str]] = None,
        max_attempts: int = 3,
    ) -> Dict[str, Any]:
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "insert or replace into missions values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mission_id, title, lane, "QUEUED", canonical_json(depends_on or []), 0, 0, max_attempts, None, None, None, None, ts, ts),
            )
            c.execute(
                "insert into mission_events(mission_id, event_type, payload_json, created_at) values(?,?,?,?)",
                (mission_id, "MISSION_CREATED", canonical_json({"title": title, "lane": lane}), ts),
            )
            c.commit()
        return self.get_mission(mission_id)

    def get_mission(self, mission_id: str) -> Dict[str, Any]:
        with self._con() as c:
            r = c.execute("select * from missions where mission_id=?", (mission_id,)).fetchone()
            if not r:
                raise KeyError(f"UNKNOWN_MISSION:{mission_id}")
            return {
                "mission_id": r["mission_id"],
                "title": r["title"],
                "lane": r["lane"],
                "state": r["state"],
                "depends_on": json.loads(r["depends_on_json"]),
                "pr_opened": bool(r["pr_opened"]),
                "attempts": int(r["attempts"]),
                "max_attempts": int(r["max_attempts"]),
                "produced_by": r["produced_by"],
                "verified_by": r["verified_by"],
                "receipt_id": r["receipt_id"],
                "last_error": r["last_error"],
            }

    def transition(self, mission_id: str, new_state: str, detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if new_state not in VALID_MISSION_STATES:
            raise ValueError(f"INVALID_WORKGRAPH_STATE:{new_state}")
        if new_state == "COMMITTED":
            m = self.get_mission(mission_id)
            if not m.get("receipt_id"):
                raise RuntimeError(f"COMMIT_REQUIRES_RECEIPT:{mission_id}")
            if not m.get("produced_by") or not m.get("verified_by") or m["produced_by"] == m["verified_by"]:
                raise RuntimeError(f"COMMIT_REQUIRES_INDEPENDENT_VERIFIER:{mission_id}")
        with self._con() as c:
            ts = now_iso()
            c.execute("update missions set state=?, updated_at=? where mission_id=?", (new_state, ts, mission_id))
            c.execute(
                "insert into mission_events(mission_id, event_type, payload_json, created_at) values(?,?,?,?)",
                (mission_id, f"STATE_{new_state}", canonical_json(detail or {}), ts),
            )
            c.commit()
        return self.get_mission(mission_id)

    def record_pr_opened(self, mission_id: str, pr_ref: str) -> Dict[str, Any]:
        """An open PR NEVER marks a mission COMMITTED; it moves to VERIFYING."""
        with self._con() as c:
            ts = now_iso()
            c.execute(
                "update missions set pr_opened=1, state='VERIFYING', updated_at=? where mission_id=?",
                (ts, mission_id),
            )
            c.execute(
                "insert into mission_events(mission_id, event_type, payload_json, created_at) values(?,?,?,?)",
                (mission_id, "PR_OPENED_NOT_DONE", canonical_json({"pr_ref": pr_ref}), ts),
            )
            c.commit()
        return self.get_mission(mission_id)

    def commit_with_receipt(
        self,
        mission_id: str,
        operation_id: str,
        produced_by: str,
        verified_by: str,
        evidence: Dict[str, Any],
    ) -> Dict[str, Any]:
        if produced_by == verified_by:
            raise RuntimeError(f"SELF_VERIFICATION_FORBIDDEN:{produced_by}")
        receipt_id = f"rcpt-{mission_id}-{sha256_hex(operation_id)[:10]}"
        saved = self.continuity.persist_receipt(
            receipt_id=receipt_id,
            mission_id=mission_id,
            operation_id=operation_id,
            produced_by=produced_by,
            verified_by=verified_by,
            payload=evidence,
        )
        with self._con() as c:
            c.execute(
                "update missions set produced_by=?, verified_by=?, receipt_id=?, state='COMMITTED', updated_at=? where mission_id=?",
                (produced_by, verified_by, receipt_id, now_iso(), mission_id),
            )
            c.execute(
                "insert into mission_events(mission_id, event_type, payload_json, created_at) values(?,?,?,?)",
                (mission_id, "COMMITTED_WITH_RECEIPT", canonical_json({"receipt_id": receipt_id, "sha256": saved["sha256"]}), now_iso()),
            )
            c.commit()
        return {"mission": self.get_mission(mission_id), **saved}

    def run_parallel_lanes(
        self,
        tasks: Dict[str, Callable[[], Dict[str, Any]]],
    ) -> Dict[str, Dict[str, Any]]:
        """Runs independent mission lanes concurrently so one lane failure never blocks others."""
        results: Dict[str, Dict[str, Any]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(tasks))) as pool:
            futs = {mid: pool.submit(fn) for mid, fn in tasks.items()}
            for mid, fut in futs.items():
                try:
                    results[mid] = fut.result()
                except Exception as exc:
                    self.transition(mid, "FAILED", {"error": str(exc)})
                    results[mid] = {"ok": False, "mission_id": mid, "error": str(exc)}
        return results
