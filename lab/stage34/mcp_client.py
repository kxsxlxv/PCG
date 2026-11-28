"""Minimal MCP streamable-HTTP client for the UNIGINE editor bridge (stdlib only)."""
from __future__ import annotations

import json
import urllib.request
import uuid


class McpError(RuntimeError):
    pass


class EditorClient:
    def __init__(self, url: str = "http://127.0.0.1:8765/mcp", timeout: float = 300.0):
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._id = 0
        self._initialize()

    def _post(self, payload: dict) -> tuple[dict, object]:
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self.session_id = sid
            body = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
        if "text/event-stream" in ctype:
            for line in body.splitlines():
                if line.startswith("data:"):
                    msg = json.loads(line[5:].strip())
                    if msg.get("id") == payload.get("id"):
                        return msg, None
            raise McpError(f"no matching SSE response for id={payload.get('id')}: {body[:500]}")
        return json.loads(body), None

    def _initialize(self) -> None:
        self._id += 1
        msg, _ = self._post({
            "jsonrpc": "2.0", "id": self._id, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "pcg-stage34-lab", "version": "1.0"},
            },
        })
        if "error" in msg:
            raise McpError(str(msg["error"]))
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            pass

    def call(self, tool: str, arguments: dict | None = None) -> dict:
        """Call a tool; returns parsed structured content or text payload.

        Raises McpError on JSON-RPC error or isError tool result.
        """
        self._id += 1
        msg, _ = self._post({
            "jsonrpc": "2.0", "id": self._id, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments or {}},
        })
        if "error" in msg:
            raise McpError(f"{tool}: {msg['error']}")
        result = msg.get("result", {})
        structured = result.get("structuredContent")
        texts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        payload = structured
        if payload is None:
            joined = "\n".join(texts)
            try:
                payload = json.loads(joined)
            except (json.JSONDecodeError, ValueError):
                payload = {"text": joined}
        if result.get("isError"):
            raise McpError(f"{tool} failed: {json.dumps(payload, ensure_ascii=False)[:2000]}")
        if isinstance(payload, dict):
            payload.setdefault("_text", "\n".join(texts))
        return payload

    def try_call(self, tool: str, arguments: dict | None = None) -> tuple[bool, dict]:
        try:
            return True, self.call(tool, arguments)
        except McpError as exc:
            return False, {"error": str(exc)}


def new_run_id(prefix: str = "run") -> str:
    import datetime
    return f"{prefix}-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
