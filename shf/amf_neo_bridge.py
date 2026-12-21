"""GENESIS — Golden Mission 001 Deliverable: NEO-R04 <-> AMF Live Health Bridge.

Discovered by CodeDen Ambition Scout (GAP-NEO-R04-AMF-HEALTH-BRIDGE):
Connects NEO-R04 routing decisions to real-time AMF backend health without modifying
the existing NEO-R04 invariants (local-first, no escalation on refusal, no paid without GO).
"""

from __future__ import annotations

import json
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
    return {
        "schema": "aspace.shf.amf-neo-health.v1",
        "backends": backends,
        "browser_available": backends.get("browser", {}).get("aggregate") == "ONLINE",
        "software_available": backends.get("process", {}).get("aggregate") == "ONLINE"
        and backends.get("filesystem", {}).get("aggregate") == "ONLINE",
    }


def enrich_routing_constraints(
    mission_lane: str,
    health_snapshot: Dict[str, Any],
) -> Dict[str, Any]:
    """Determines whether a lane may proceed directly or requires alternate transport."""
    if mission_lane == "browser":
        if health_snapshot.get("browser_available"):
            return {"lane": "browser", "can_execute": True, "preferred_transport": "amf.m1.chrome-native-messaging"}
        return {
            "lane": "browser",
            "can_execute": False,
            "reason": "BROWSER_BACKEND_UNAVAILABLE",
            "alternate_candidates": ["harness.agent_desktop"],
            "isolate_from_software_lanes": True,
        }
    return {
        "lane": mission_lane,
        "can_execute": bool(health_snapshot.get("software_available", True)),
        "preferred_transport": "harness.cli_anything",
    }
