"""Quota-aware Continuity — primitive du Source Control & Capacity Continuity Engine.

Ce n'est pas un sixième moteur : c'est une extension du moteur de continuité
(ContinuityStore + SourceControlCapacityEngine) et du courtier multimodèle.

Quand un fournisseur de modèle devient indisponible (quota épuisé, limite de débit,
surcharge, panne), la primitive :
  1. détecte l'indisponibilité à partir du signal d'erreur et la persiste ;
  2. sauvegarde le travail en cours dans un checkpoint fencé ;
  3. libère proprement le bail de mission (fence conservé : l'ancien agent reste exclu) ;
  4. confie la suite à un autre agent disponible et autorisé (jamais un agent non autorisé,
     jamais un fournisseur épuisé) ; sans candidat, la mission est PARQUÉE durablement ;
  5. reprend depuis les changesets et checkpoints ;
  6. réconcilie les résultats sans doublon (un résultat par étape, fence valide).

Aucune dépense : la primitive n'active jamais de dépassement payant ("overages") ;
un fournisseur épuisé n'est réutilisé qu'après sa fenêtre de remise à zéro.
Bibliothèque standard uniquement.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from .continuity import FencingTokenRejectedError, now_iso, sha256_hex

UNAVAILABLE_PATTERNS = [
    # Quota first: providers often send quota exhaustion as HTTP 429, and the longer outage wins.
    (re.compile(r"quota|exhausted|insufficient.?credit|usage limit|weekly limit|resource_exhausted", re.I), "QUOTA_EXHAUSTED"),
    (re.compile(r"\b429\b|too many requests|rate.?limit", re.I), "RATE_LIMITED"),
    (re.compile(r"\b529\b|overloaded", re.I), "OVERLOADED"),
    (re.compile(r"\b503\b|service unavailable|\b502\b|bad gateway|connection refused|timed? ?out", re.I), "DOWN"),
]

AVAILABLE = "AVAILABLE"


class NoEligibleAgentError(RuntimeError):
    pass


def _parse_ts(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def classify_provider_signal(signal: str | Dict[str, Any]) -> Optional[str]:
    """Return an unavailability state for an error signal, or None for ordinary errors."""
    if isinstance(signal, dict):
        status = signal.get("status") or signal.get("http_status")
        text = " ".join(str(v) for v in (status, signal.get("code"), signal.get("message"), signal.get("error")) if v)
    else:
        text = str(signal)
    for rx, state in UNAVAILABLE_PATTERNS:
        if rx.search(text):
            return state
    return None


class QuotaAwareContinuity:
    def __init__(self, engine: Any, agents: Iterable[Dict[str, Any]]):
        """engine: SourceControlCapacityEngine. agents: [{agent_id, provider, authorized, capabilities}]."""
        self.engine = engine
        self.store = engine.continuity
        self.agents = [dict(a) for a in agents]
        self._init_tables()

    def _con(self):
        return self.store._con()

    def _init_tables(self) -> None:
        with self._con() as c:
            c.executescript("""
            create table if not exists qc_provider_status(
              provider text primary key,
              state text not null,
              reset_at text,
              evidence_sha256 text,
              updated_at text not null
            );
            create table if not exists qc_handoffs(
              handoff_id text primary key,
              mission_id text not null,
              resource_id text not null,
              from_agent text not null,
              from_fence integer not null,
              to_agent text,
              to_fence integer,
              checkpoint_sha256 text not null,
              reason text not null,
              outcome text not null,
              created_at text not null,
              unique(mission_id, resource_id, from_fence)
            );
            create table if not exists qc_step_results(
              mission_id text not null,
              resource_id text not null,
              step_id text not null,
              agent_id text not null,
              fence_seq integer not null,
              output_sha256 text not null,
              created_at text not null,
              primary key(mission_id, resource_id, step_id)
            );
            """)

    # 1. Détection
    def detect_unavailability(self, provider: str, signal: str | Dict[str, Any], reset_at: Optional[str] = None) -> Optional[str]:
        state = classify_provider_signal(signal)
        if state is None:
            return None
        with self._con() as c:
            c.execute(
                "insert or replace into qc_provider_status values(?,?,?,?,?)",
                (provider, state, reset_at, sha256_hex({"provider": provider, "signal": signal if isinstance(signal, dict) else str(signal)}), now_iso()),
            )
            c.commit()
        return state

    def mark_available(self, provider: str) -> None:
        with self._con() as c:
            c.execute("insert or replace into qc_provider_status values(?,?,?,?,?)", (provider, AVAILABLE, None, None, now_iso()))
            c.commit()

    def provider_state(self, provider: str, now_ts: Optional[float] = None) -> str:
        with self._con() as c:
            r = c.execute("select * from qc_provider_status where provider=?", (provider,)).fetchone()
        if not r or r["state"] == AVAILABLE:
            return AVAILABLE
        reset = _parse_ts(r["reset_at"])
        if reset is not None and (now_ts if now_ts is not None else time.time()) >= reset:
            return AVAILABLE
        return r["state"]

    # 2 + 3. Checkpoint puis libération du bail
    def checkpoint_and_release(
        self,
        mission_id: str,
        resource_id: str,
        agent_id: str,
        fence_seq: int,
        step_index: int,
        step_id: str,
        work_in_progress: Dict[str, Any],
    ) -> Dict[str, Any]:
        digest = self.store.save_checkpoint(
            resource_id, mission_id, step_index, step_id, "SUSPENDED_PROVIDER_UNAVAILABLE",
            work_in_progress, agent_id, fence_seq,
        )
        rel = self.store.release_lease(resource_id, agent_id, fence_seq)
        return {"checkpoint_sha256": digest, **rel}

    # 4. Choix du successeur
    def select_successor(self, exclude_agent: str, required_capability: Optional[str] = None, now_ts: Optional[float] = None) -> Dict[str, Any]:
        for a in self.agents:
            if a["agent_id"] == exclude_agent or a.get("authorized") is not True:
                continue
            if required_capability and required_capability not in (a.get("capabilities") or []):
                continue
            if self.provider_state(a["provider"], now_ts=now_ts) != AVAILABLE:
                continue
            return a
        raise NoEligibleAgentError(f"NO_ELIGIBLE_AGENT:capability={required_capability}")

    def handoff_on_unavailability(
        self,
        mission_id: str,
        resource_id: str,
        agent_id: str,
        provider: str,
        fence_seq: int,
        step_index: int,
        step_id: str,
        work_in_progress: Dict[str, Any],
        signal: str | Dict[str, Any],
        reset_at: Optional[str] = None,
        required_capability: Optional[str] = None,
        ttl_s: float = 300.0,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Full sequence, idempotent per (mission, resource, from_fence)."""
        with self._con() as c:
            prior = c.execute(
                "select * from qc_handoffs where mission_id=? and resource_id=? and from_fence=?",
                (mission_id, resource_id, int(fence_seq)),
            ).fetchone()
        if prior:
            return dict(prior)
        state = self.detect_unavailability(provider, signal, reset_at=reset_at)
        if state is None:
            raise ValueError("SIGNAL_NOT_A_PROVIDER_UNAVAILABILITY")
        cp = self.checkpoint_and_release(mission_id, resource_id, agent_id, fence_seq, step_index, step_id, work_in_progress)
        to_agent = None
        to_fence = None
        outcome = "PARKED_DURABLE"
        try:
            succ = self.select_successor(agent_id, required_capability=required_capability, now_ts=now_ts)
            to_fence = self.store.acquire_lease(resource_id, succ["agent_id"], mission_id, ttl_s=ttl_s)
            to_agent = succ["agent_id"]
            outcome = "HANDED_OFF"
        except NoEligibleAgentError:
            pass
        row = {
            "handoff_id": f"qc-{sha256_hex({'m': mission_id, 'r': resource_id, 'f': int(fence_seq)})[:16]}",
            "mission_id": mission_id,
            "resource_id": resource_id,
            "from_agent": agent_id,
            "from_fence": int(fence_seq),
            "to_agent": to_agent,
            "to_fence": to_fence,
            "checkpoint_sha256": cp["checkpoint_sha256"],
            "reason": state,
            "outcome": outcome,
            "created_at": now_iso(),
        }
        with self._con() as c:
            c.execute(
                "insert or ignore into qc_handoffs values(?,?,?,?,?,?,?,?,?,?,?)",
                tuple(row[k] for k in ("handoff_id", "mission_id", "resource_id", "from_agent", "from_fence", "to_agent", "to_fence", "checkpoint_sha256", "reason", "outcome", "created_at")),
            )
            c.commit()
        return row

    def adopt_parked(self, mission_id: str, resource_id: str, required_capability: Optional[str] = None, ttl_s: float = 300.0, now_ts: Optional[float] = None) -> Dict[str, Any]:
        """Later pass: hand a parked mission to an agent that became available."""
        with self._con() as c:
            r = c.execute(
                "select * from qc_handoffs where mission_id=? and resource_id=? and outcome='PARKED_DURABLE' order by from_fence desc limit 1",
                (mission_id, resource_id),
            ).fetchone()
        if not r:
            raise KeyError(f"NO_PARKED_HANDOFF:{mission_id}")
        succ = self.select_successor(r["from_agent"], required_capability=required_capability, now_ts=now_ts)
        fence = self.store.acquire_lease(resource_id, succ["agent_id"], mission_id, ttl_s=ttl_s)
        with self._con() as c:
            c.execute(
                "update qc_handoffs set to_agent=?, to_fence=?, outcome='HANDED_OFF_AFTER_PARK' where handoff_id=?",
                (succ["agent_id"], fence, r["handoff_id"]),
            )
            c.commit()
        return {"handoff_id": r["handoff_id"], "to_agent": succ["agent_id"], "to_fence": fence}

    # 5. Reprise
    def resume_for(self, mission_id: str, resource_id: str, agent_id: str, fence_seq: int) -> Dict[str, Any]:
        self.store.validate_fence(resource_id, agent_id, fence_seq)
        checkpoints = self.store.load_checkpoints(mission_id)
        ctx = self.engine.resume_mission(mission_id)
        with self._con() as c:
            h = c.execute(
                "select checkpoint_sha256 from qc_handoffs where mission_id=? and resource_id=? order by from_fence desc limit 1",
                (mission_id, resource_id)).fetchone()
        # Resume from the exact checkpoint this resource's handoff sealed, not from whatever
        # checkpoint another run of the same mission wrote last.
        last = next((cp for cp in reversed(checkpoints) if h and cp["sha256"] == h["checkpoint_sha256"]), None)
        if last is None and checkpoints and not h:
            last = checkpoints[-1]
        with self._con() as c:
            done = [r["step_id"] for r in c.execute(
                "select step_id from qc_step_results where mission_id=? and resource_id=? order by created_at asc",
                (mission_id, resource_id)).fetchall()]
        return {
            "schema": "aspace.shf.quota-resume.v1",
            "mission_id": mission_id,
            "agent_id": agent_id,
            "fence_seq": int(fence_seq),
            "resume_from_step_index": (last["step_index"] if last else -1),
            "resume_from_step_id": (last["step_id"] if last else None),
            "work_in_progress": (last["payload"] if last else None),
            "completed_steps": done,
            "changesets": [cs["changeset_id"] for cs in ctx["changesets"]],
            "pending_outbox": len(ctx["pending_outbox"]),
        }

    # 6. Réconciliation sans doublon
    def submit_result(self, mission_id: str, resource_id: str, step_id: str, agent_id: str, fence_seq: int, output: Dict[str, Any]) -> Dict[str, Any]:
        try:
            self.store.validate_fence(resource_id, agent_id, fence_seq)
        except FencingTokenRejectedError as exc:
            return {"accepted": False, "reason": f"STALE_OR_FOREIGN_AGENT:{exc}"}
        digest = sha256_hex(output)
        with self._con() as c:
            existing = c.execute(
                "select * from qc_step_results where mission_id=? and resource_id=? and step_id=?",
                (mission_id, resource_id, step_id)).fetchone()
            if existing:
                return {"accepted": False, "reason": "DUPLICATE_STEP_RESULT", "kept_output_sha256": existing["output_sha256"], "kept_agent": existing["agent_id"]}
            c.execute("insert into qc_step_results values(?,?,?,?,?,?,?)",
                      (mission_id, resource_id, step_id, agent_id, int(fence_seq), digest, now_iso()))
            c.commit()
        return {"accepted": True, "output_sha256": digest}

    def reconcile(self, mission_id: str, resource_id: str, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        accepted, rejected = [], []
        for r in results:
            res = self.submit_result(mission_id, resource_id, r["step_id"], r["agent_id"], int(r["fence_seq"]), r["output"])
            (accepted if res["accepted"] else rejected).append({"step_id": r["step_id"], "agent_id": r["agent_id"], **res})
        with self._con() as c:
            rows = c.execute(
                "select step_id, output_sha256 from qc_step_results where mission_id=? and resource_id=? order by step_id asc",
                (mission_id, resource_id)).fetchall()
        ledger = [dict(x) for x in rows]
        return {"accepted": accepted, "rejected": rejected, "unique_steps": len(ledger), "ledger_sha256": sha256_hex(ledger)}
