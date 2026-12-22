"""Fail-closed contracts for the AMF gateway client and the NEO-R04 health bridge.

Reproduces two defects reported on release/genesis-shf-001 at 9225e2d8:
  D1  the MCP client accepted a reply whose JSON-RPC id or operation_id did not match
      the request, and a tool result flagged isError=true, as a success;
  D2  the health bridge (and the drift radar) accepted a snapshot whose captured_at_ms
      was missing or in the future.
Every test uses a real loopback HTTP server or a pure function; no AMF daemon is needed.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shf.amf_gateway_client import AmfGatewayClient  # noqa: E402
from shf.amf_neo_bridge import enrich_routing_constraints  # noqa: E402
from shf.capabilities.workspace_drift_radar import inspect_amf  # noqa: E402


class _Gateway(BaseHTTPRequestHandler):
    mode = "ok"

    def log_message(self, *a):  # quiet
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in req:
            self.send_response(202); self.end_headers(); return
        rid = req["id"]
        if req["method"] == "initialize":
            body = {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2025-03-26"}}
        else:
            args = req["params"]["arguments"]
            op = args.get("operation_id")
            payload = {"status": "SUCCEEDED", "operation_id": op}
            result = {"structuredContent": {"result": json.dumps(payload)}}
            mode = type(self).mode
            if mode == "wrong_id":
                rid = rid + 41
            elif mode == "wrong_op":
                payload["operation_id"] = "someone-else"
                result = {"structuredContent": {"result": json.dumps(payload)}}
            elif mode == "is_error":
                result = {"isError": True, "content": [{"type": "text", "text": json.dumps(payload)}]}
            elif mode == "sse_mixed":
                other = {"jsonrpc": "2.0", "id": rid + 7, "result": {"structuredContent": {"result": json.dumps(payload)}}}
                mine = {"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": "denied"}]}}
                raw = f"data: {json.dumps(mine)}\n\ndata: {json.dumps(other)}\n\n".encode()
                self.send_response(200); self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            body = {"jsonrpc": "2.0", "id": rid, "result": result}
        raw = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


class AmfClientFailsClosed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), _Gateway)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def _exec(self, mode):
        _Gateway.mode = mode
        c = AmfGatewayClient(gateway_url=self.url, timeout_s=5)
        return c.execute("machine.process", "read", "op-123", {}, "read")

    def test_matching_reply_is_accepted(self):
        self.assertEqual(self._exec("ok")["operation_id"], "op-123")

    def test_reply_with_other_rpc_id_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "MCP_RPC_ID_MISMATCH"):
            self._exec("wrong_id")

    def test_reply_for_other_operation_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "AMF_OPERATION_ID_MISMATCH"):
            self._exec("wrong_op")

    def test_tool_result_flagged_is_error_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "MCP_TOOL_ERROR"):
            self._exec("is_error")

    def test_sse_uses_the_message_for_this_request(self):
        with self.assertRaisesRegex(RuntimeError, "MCP_TOOL_ERROR"):
            self._exec("sse_mixed")


class HealthFreshnessFailsClosed(unittest.TestCase):
    NOW = 1_800_000_000_000
    OK = {"browser_available": True, "software_available": True}

    def test_fresh_snapshot_is_accepted(self):
        r = enrich_routing_constraints("browser", dict(self.OK, captured_at_ms=self.NOW - 100), now_ms=self.NOW)
        self.assertTrue(r["can_execute"])

    def test_missing_timestamp_is_rejected(self):
        for lane in ("browser", "software"):
            r = enrich_routing_constraints(lane, dict(self.OK), now_ms=self.NOW)
            self.assertFalse(r["can_execute"], lane)
            self.assertEqual(r["reason"], "MISSING_HEALTH_TIMESTAMP")

    def test_future_timestamp_is_rejected(self):
        r = enrich_routing_constraints("software", dict(self.OK, captured_at_ms=self.NOW + 60_000), now_ms=self.NOW)
        self.assertFalse(r["can_execute"])
        self.assertEqual(r["reason"], "FUTURE_HEALTH_TIMESTAMP")

    def test_refresh_without_timestamp_is_rejected(self):
        r = enrich_routing_constraints("browser", dict(self.OK, captured_at_ms=self.NOW - 60_000), now_ms=self.NOW,
                                       refresh_fn=lambda: dict(self.OK))
        self.assertFalse(r["can_execute"])
        self.assertEqual(r["reason"], "MISSING_HEALTH_TIMESTAMP_AFTER_REFRESH")

    def test_software_lane_without_availability_flag_fails_closed(self):
        r = enrich_routing_constraints("software", {"captured_at_ms": self.NOW}, now_ms=self.NOW)
        self.assertFalse(r["can_execute"])

    def test_radar_flags_future_and_missing_health(self):
        backends = {"process": {"aggregate": "ONLINE"}}
        future = inspect_amf(probe=lambda: {"captured_at_ms": int(time.time() * 1000) + 60_000, "backends": backends})
        self.assertIn("AMF_HEALTH_FROM_FUTURE", future["findings"])
        self.assertFalse(future["fresh"])
        missing = inspect_amf(probe=lambda: {"backends": backends})
        self.assertIn("AMF_HEALTH_TIMESTAMP_MISSING", missing["findings"])
        self.assertFalse(missing["fresh"])


if __name__ == "__main__":
    unittest.main()
