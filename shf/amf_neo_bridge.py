"""GENESIS — Golden Mission 001 Deliverable: NEO-R04 <-> AMF Live Health Bridge.

Discovered by CodeDen Ambition Scout (GAP-NEO-R04-AMF-HEALTH-BRIDGE):
Connects NEO-R04 routing decisions to real-time AMF backend health with explicit
freshness gating (max_health_age_ms) without altering NEO-R04 invariants.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.request import urlopen


def load_amf_runtime_urls(runtime_json_path: Optional[Path] = None) -> Dict[str, str]:
    path = runtime_json_path or (Path.home() / ".aspace" / "dc" / "run" / "runtime.json")
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    urls = data.get("health_urls") or {}
    return {k: str(v) for k, v in urls.items()}


def probe_amf_health_snapshot(
    health_urls: Optional[Dict[str, str]] = None,
    timeout_s: float = 1.5,
    fetch_fn: Optional[Callable[[str, float], Dict[str, Any]]] = None,
    captured_at_ms: Optional[int] = None,
) -> Dict[str, Any]:
    urls = health_urls if health_urls is not None else load_amf_runtime_urls()
    backends: Dict[str, Dict[str, Any]] = {}
    for name, url in urls.items():
        try:
            if fetch_fn is not None:
                data = fetch_fn(url, timeout_s)
            else:
                with urlopen(url, timeout=timeout_s) as r:
                    data = json.loads(r.read().decode("utf-8"))
            backends[name] = {
                "aggregate": data.get("aggregate", "UNKNOWN"),
                "worker": data.get("worker"),
                "fencing_token": data.get("fencing_token"),
                "capabilities": data.get("capabilities", {}),
            }
        except Exception as exc:
            backends[name] = {"aggregate": "UNAVAILABLE", "error": str(exc)}
    now_ms = int(captured_at_ms if captured_at_ms is not None else time.time() * 1000)
    return {
        "schema": "aspace.shf.amf-neo-health.v1",
        "captured_at_ms": now_ms,
        "backends": backends,
        "browser_available": backends.get("browser", {}).get("aggregate") == "ONLINE",
        "software_available": backends.get("process", {}).get("aggregate") == "ONLINE"
        and backends.get("filesystem", {}).get("aggregate") == "ONLINE",
    }


# Tolerated clock skew between the AMF host and this process for a "future" snapshot.
MAX_HEALTH_CLOCK_SKEW_MS = 1000


def _health_age(snapshot: Dict[str, Any], cur_ms: int, max_health_age_ms: int) -> tuple:
    """Return (age_ms, reason). reason is None only for a timestamped, present, fresh snapshot."""
    captured = snapshot.get("captured_at_ms") if isinstance(snapshot, dict) else None
    if isinstance(captured, bool) or not isinstance(captured, (int, float)):
        return None, "MISSING_HEALTH_TIMESTAMP"
    age_ms = cur_ms - int(captured)
    if age_ms < -MAX_HEALTH_CLOCK_SKEW_MS:
        return age_ms, "FUTURE_HEALTH_TIMESTAMP"
    if age_ms > max_health_age_ms:
        return age_ms, "STALE_HEALTH_SNAPSHOT"
    return age_ms, None


def enrich_routing_constraints(
    mission_lane: str,
    health_snapshot: Dict[str, Any],
    max_health_age_ms: int = 5000,
    now_ms: Optional[int] = None,
    refresh_fn: Optional[Callable[[], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Determines lane eligibility, fail-closed on stale, future or untimestamped health."""
    cur_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    stale_rejected = False
    active_snap = health_snapshot
    age_ms, reason = _health_age(health_snapshot, cur_ms, max_health_age_ms)
    if reason is not None:
        stale_rejected = True
        if reason != "STALE_HEALTH_SNAPSHOT" or refresh_fn is None:
            return {
                "lane": mission_lane,
                "can_execute": False,
                "reason": reason,
                "stale_rejected": True,
                "age_ms": age_ms,
                "max_health_age_ms": max_health_age_ms,
            }
        active_snap = refresh_fn()
        age_ms, reason2 = _health_age(active_snap, cur_ms, max_health_age_ms)
        if reason2 is not None:
            return {
                "lane": mission_lane,
                "can_execute": False,
                "reason": reason2 + "_AFTER_REFRESH",
                "stale_rejected": True,
                "age_ms": age_ms,
            }

    if mission_lane == "browser":
        if active_snap.get("browser_available"):
            return {
                "lane": "browser",
                "can_execute": True,
                "preferred_transport": "amf.m1.chrome-native-messaging",
                "stale_rejected": stale_rejected,
                "age_ms": age_ms,
            }
        return {
            "lane": "browser",
            "can_execute": False,
            "reason": "BROWSER_BACKEND_UNAVAILABLE",
            "alternate_candidates": ["harness.agent_desktop"],
            "isolate_from_software_lanes": True,
            "stale_rejected": stale_rejected,
            "age_ms": age_ms,
        }
    return {
        "lane": mission_lane,
        "can_execute": bool(active_snap.get("software_available", False)),
        "preferred_transport": "harness.cli_anything",
        "stale_rejected": stale_rejected,
        "age_ms": age_ms,
    }
