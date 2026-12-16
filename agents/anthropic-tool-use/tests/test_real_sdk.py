"""The real `anthropic` client against a local stub of the Messages API: checks that the request the agent builds
(beta flag, fallbacks, tools, tool results with SDK blocks in the history) serializes and parses with the pinned SDK."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic

import agent
import mock

REPLIES = [
    {
        "content": [
            {
                "type": "tool_use",
                "id": "toolu_1",
                "name": "geocode",
                "input": {"address": "10 Main St, Springfield, ZZ 00001"},
            }
        ],
        "stop_reason": "tool_use",
    },
    {"content": [{"type": "text", "text": "It is at 30.000203, -139.998951."}], "stop_reason": "end_turn"},
]


def _serve(requests):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
            reply = REPLIES[len(requests) - 1]
            msg = {
                "id": f"msg_{len(requests)}",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 10},
                **reply,
            }
            data = json.dumps(msg).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_real_sdk_round_trip():
    requests = []
    server = _serve(requests)
    try:
        claude = anthropic.Anthropic(
            api_key="sk-test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0
        )
        out = agent.run_agent("Where is 10 Main St, Springfield, ZZ 00001?", claude, mock.mock_mollusk_client())
    finally:
        server.shutdown()
    assert out == "It is at 30.000203, -139.998951."
    assert len(requests) == 2
    first, second = requests
    assert first["path"].startswith("/v1/messages")
    assert "server-side-fallback-2026-07-01" in first["headers"].get("anthropic-beta", "")
    assert first["body"]["fallbacks"] == "default"
    assert first["body"]["model"] == agent.MODEL
    msgs = second["body"]["messages"]
    assert msgs[1] == {"role": "assistant", "content": REPLIES[0]["content"]}
    result = msgs[2]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_1"
    assert json.loads(result["content"])["code"] == "OK"
