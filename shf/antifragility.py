"""Saga G — Antifragility Engine (Incident -> Repair -> Regression Test -> Promote -> Reuse).

Hard invariant:
NO repair can be promoted to the active capability/lessons catalog unless its
dedicated regression test passed AND carries a SHA-256 receipt.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from .continuity import canonical_json, now_iso, sha256_hex


class UntestedRepairPromotionError(RuntimeError):
    """Raised when attempting to promote a repair without a passing regression test receipt."""


class AntifragilityEngine:
    """Capitalizes incidents into tested, reusable regression assets & routing lessons."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _con(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("pragma journal_mode=WAL")
        return c

    def _init_db(self) -> None:
        with self._con() as c:
            c.executescript("""
            create table if not exists antifragile_lessons(
              lesson_id text primary key,
              incident_class text not null,
              source_component text not null,
              reconciliation_note text not null,
              repair_action_json text not null,
              regression_test_id text,
              regression_test_passed integer not null default 0,
              receipt_sha256 text,
              promoted integer not null default 0,
              reuse_count integer not null default 0,
              created_at text not null,
              updated_at text not null
            );
            """)

    def record_incident_repair(
        self,
        lesson_id: str,
        incident_class: str,
        source_component: str,
        reconciliation_note: str,
        repair_action: Dict[str, Any],
        regression_test_id: Optional[str] = None,
        regression_test_passed: bool = False,
        receipt_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        ts = now_iso()
        with self._con() as c:
            c.execute(
                "insert or replace into antifragile_lessons values(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    lesson_id,
                    incident_class,
                    source_component,
                    reconciliation_note,
                    canonical_json(repair_action),
                    regression_test_id,
                    1 if regression_test_passed else 0,
                    receipt_sha256,
                    0,
                    0,
                    ts,
                    ts,
                ),
            )
            c.commit()
        return self.get_lesson(lesson_id)

    def promote_repair_to_catalog(self, lesson_id: str) -> Dict[str, Any]:
        lesson = self.get_lesson(lesson_id)
        if not lesson["regression_test_id"] or not lesson["regression_test_passed"]:
            raise UntestedRepairPromotionError(
                f"REPAIR_REQUIRES_PASSING_REGRESSION_TEST:{lesson_id}"
            )
        if not lesson["receipt_sha256"]:
            raise UntestedRepairPromotionError(
                f"REPAIR_REQUIRES_SHA256_RECEIPT:{lesson_id}"
            )
        with self._con() as c:
            c.execute(
                "update antifragile_lessons set promoted=1, updated_at=? where lesson_id=?",
                (now_iso(), lesson_id),
            )
            c.commit()
        return self.get_lesson(lesson_id)

    def lookup_promoted_lesson(self, incident_class: str) -> Optional[Dict[str, Any]]:
        with self._con() as c:
            row = c.execute(
                "select * from antifragile_lessons where incident_class=? and promoted=1 order by updated_at desc limit 1",
                (incident_class,),
            ).fetchone()
            if not row:
                return None
            c.execute(
                "update antifragile_lessons set reuse_count=reuse_count+1, updated_at=? where lesson_id=?",
                (now_iso(), row["lesson_id"]),
            )
            c.commit()
            return self.get_lesson(row["lesson_id"])

    def get_lesson(self, lesson_id: str) -> Dict[str, Any]:
        with self._con() as c:
            r = c.execute("select * from antifragile_lessons where lesson_id=?", (lesson_id,)).fetchone()
            if not r:
                raise KeyError(f"UNKNOWN_LESSON:{lesson_id}")
            return {
                "lesson_id": r["lesson_id"],
                "incident_class": r["incident_class"],
                "source_component": r["source_component"],
                "reconciliation_note": r["reconciliation_note"],
                "repair_action": json.loads(r["repair_action_json"]),
                "regression_test_id": r["regression_test_id"],
                "regression_test_passed": bool(r["regression_test_passed"]),
                "receipt_sha256": r["receipt_sha256"],
                "promoted": bool(r["promoted"]),
                "reuse_count": int(r["reuse_count"]),
            }

    def export_catalog(self) -> Dict[str, Any]:
        with self._con() as c:
            rows = c.execute("select lesson_id from antifragile_lessons order by created_at asc").fetchall()
        items = [self.get_lesson(r["lesson_id"]) for r in rows]
        out = {"schema": "aspace.shf.antifragile-catalog.v1", "count": len(items), "lessons": items}
        out["sha256"] = sha256_hex(out)
        return out
