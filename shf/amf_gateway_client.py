"""Minimal stdlib MCP client (streamable HTTP) for the local AMF gateway.

Used by AMADEUS to invoke AMF capabilities (process, authenticated Chrome, API catalogue)
through the gateway's typed, receipted surface instead of raw subprocess calls.
Loopback only: the gateway refuses non-loopback binds, and so does this client.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

DEFAULT_RUNTIME = Path.home() / ".aspace" / "dc" / "run" / "runtime.json"


class AmfGatewayClient:
    def __init__(self, gateway_url: Optional[str] = None, runtime_json: Path = DEFAULT_RUNTIME, timeout_s: float = 180.0):
        if gateway_url is None:
            gateway_url = json.loads(Path(runtime_json).read_text(encoding="utf-8"))["gateway_url"]
        host = urlparse(gateway_url).hostname
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError(f"NON_LOOPBACK_GATEWAY_REFUSED:{host}")
        self.url = gateway_url
        self.timeout_s = timeout_s
        self.session_id: Optional[str] = None
        self._rid = 0
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "amadeus-shf", "version": "1"}})
        self._rpc("notifications/initialized", notify=True)

    def _rpc(self, method: str, params: Optional[Dict[str, Any]] = None, notify: bool = False) -> Any:
        body: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self._rid += 1
            body["id"] = self._rid
        req = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        if self.session_id:
            req.add_header("Mcp-Session-Id", self.session_id)
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            self.session_id = r.headers.get("Mcp-Session-Id") or self.session_id
            raw = r.read().decode("utf-8", "replace")
        if notify or not raw.strip():
            return None
        if raw.lstrip().startswith("{"):
            return json.loads(raw)
        last = None
        for line in raw.splitlines():
            if line.startswith("data:"):
                last = json.loads(line[5:].strip())
        return last

    def call(self, tool: str, arguments: Dict[str, Any]) -> Any:
        res = self._rpc("tools/call", {"name": tool, "arguments": arguments}) or {}
        if res.get("error"):
            raise RuntimeError(f"MCP_ERROR:{res['error']}")
        r = res.get("result") or {}
        val = (r.get("structuredContent") or {}).get("result")
        if val is None and r.get("content"):
            val = r["content"][0].get("text")
        try:
            return json.loads(val) if isinstance(val, str) else val
        except ValueError:
            return val

    def execute(self, capability: str, action: str, operation_id: str, payload: Dict[str, Any], risk_class: str, scope: str = "default") -> Dict[str, Any]:
        return self.call("amf_execute", {
            "capability": capability, "action": action, "operation_id": operation_id,
            "payload": payload, "risk_class": risk_class, "scope": scope,
        })
