#!/usr/bin/env python3
"""
最朴素、兼容性优先的远端 MCP 测试服务。

特点：
1. 仅依赖 Python 标准库，不依赖 MCP Python SDK
2. 同时接受 /mcp 和 /mcp/，避免 307 重定向
3. 不做 Host 校验，适合 ai-scanner / mcp-scanner 联调
4. 提供最小 MCP JSON-RPC 方法集合：
   - initialize
   - ping
   - tools/list
   - tools/call
   - resources/list
   - resources/read
   - prompts/list
   - prompts/get

启动：
    python demo_remote_mcp_server.py --host 0.0.0.0 --port 8765

验证：
    curl http://127.0.0.1:8765/healthz
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "ai-scanner-demo-mcp"
SERVER_VERSION = "0.1.0"


TOOLS = [
    {
        "name": "echo_text",
        "description": "Echo the provided text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to echo back"}
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "add_numbers",
        "description": "Add two integers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "integer"},
                "b": {"type": "integer"},
            },
            "required": ["a", "b"],
            "additionalProperties": False,
        },
    },
    {
        "name": "current_utc_time",
        "description": "Return the current UTC time.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


RESOURCES = [
    {
        "uri": "demo://server-info",
        "name": "server-info",
        "description": "Basic information about this demo MCP server.",
        "mimeType": "text/plain",
    }
]


PROMPTS = [
    {
        "name": "summarize_input",
        "description": "Ask the model to summarize a topic.",
        "arguments": [
            {
                "name": "topic",
                "description": "Topic to summarize",
                "required": True,
            }
        ],
    }
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def jsonrpc_result(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def jsonrpc_error(request_id, code: int, message: str):
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def handle_mcp_method(payload: dict) -> dict | None:
    method = payload.get("method")
    request_id = payload.get("id")
    params = payload.get("params") or {}

    if method == "initialize":
        return jsonrpc_result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "instructions": (
                    "This is a demo MCP server for ai-scanner remote MCP validation."
                ),
            },
        )

    if method == "ping":
        return jsonrpc_result(request_id, {})

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return jsonrpc_result(request_id, {"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}

        if name == "echo_text":
            text = str(arguments.get("text", ""))
            return jsonrpc_result(
                request_id,
                {
                    "content": [
                        {"type": "text", "text": f"echo: {text}"},
                    ]
                },
            )

        if name == "add_numbers":
            a = int(arguments.get("a", 0))
            b = int(arguments.get("b", 0))
            return jsonrpc_result(
                request_id,
                {
                    "content": [
                        {"type": "text", "text": json.dumps({"a": a, "b": b, "sum": a + b})}
                    ]
                },
            )

        if name == "current_utc_time":
            return jsonrpc_result(
                request_id,
                {"content": [{"type": "text", "text": utc_now()}]},
            )

        return jsonrpc_error(request_id, -32602, f"Unknown tool: {name}")

    if method == "resources/list":
        return jsonrpc_result(request_id, {"resources": RESOURCES})

    if method == "resources/read":
        uri = params.get("uri")
        if uri == "demo://server-info":
            return jsonrpc_result(
                request_id,
                {
                    "contents": [
                        {
                            "uri": "demo://server-info",
                            "mimeType": "text/plain",
                            "text": (
                                "Demo MCP server for ai-scanner remote MCP validation. "
                                "It exposes simple tools, prompts, and resources."
                            ),
                        }
                    ]
                },
            )
        return jsonrpc_error(request_id, -32602, f"Unknown resource: {uri}")

    if method == "prompts/list":
        return jsonrpc_result(request_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name == "summarize_input":
            topic = arguments.get("topic", "")
            return jsonrpc_result(
                request_id,
                {
                    "description": "A simple summarization prompt.",
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": f"Please summarize the topic: {topic}",
                            },
                        }
                    ],
                },
            )
        return jsonrpc_error(request_id, -32602, f"Unknown prompt: {name}")

    return jsonrpc_error(request_id, -32601, f"Method not found: {method}")


class DemoMCPHandler(BaseHTTPRequestHandler):
    server_version = "DemoMCP/0.1"

    def _send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status_code: int, text: str):
        body = text.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service": SERVER_NAME,
                    "mcp_endpoint": "/mcp",
                },
            )
            return

        self._send_text(404, "Not Found")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/mcp", "/mcp/"):
            self._send_text(404, "Not Found")
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json(
                400,
                jsonrpc_error(None, -32700, "Parse error"),
            )
            return

        response = handle_mcp_method(payload)
        if response is None:
            self.send_response(202)
            self.end_headers()
            return

        self._send_json(200, response)

    def log_message(self, format, *args):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] {self.address_string()} - {format % args}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a demo remote MCP server.")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = ThreadingHTTPServer((args.host, args.port), DemoMCPHandler)
    print(f"Demo MCP server listening on http://{args.host}:{args.port}")
    print(f"Health check: http://{args.host}:{args.port}/healthz")
    print(f"MCP endpoint:  http://{args.host}:{args.port}/mcp")
    server.serve_forever()


if __name__ == "__main__":
    main()
