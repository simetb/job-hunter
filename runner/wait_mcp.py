#!/usr/bin/env python3
"""Minimal MCP server (stdio) with a single tool: `wait`, a 10-second pause.

Agents have no shell or other way to pause when a portal answers 429.
It takes no parameters and accesses neither files nor the network.
"""

import json
import sys
import time

SECONDS = 10
TOOL = {
    "name": "wait",
    "description": "Waits 10 seconds. Use it when a portal answers 429, before continuing.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
}


def respond(method: str, params: dict) -> dict | None:
    """Result of the request, or None if the method does not exist."""
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "wait", "version": "1.0.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call" and params.get("name") == "wait":
        time.sleep(SECONDS)
        return {"content": [{"type": "text", "text": "Wait finished. Continue."}]}
    return None


def main() -> None:
    for line in sys.stdin.buffer:  # bytes: JSON is UTF-8, on Windows too
        message = json.loads(line)
        if "id" not in message or "method" not in message:  # notifications get no reply
            continue
        result = respond(message["method"], message.get("params") or {})
        response = {"jsonrpc": "2.0", "id": message["id"]}
        if result is None:
            response["error"] = {"code": -32601, "message": "Method not available"}
        else:
            response["result"] = result
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
