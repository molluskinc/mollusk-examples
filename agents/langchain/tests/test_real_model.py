"""The real ChatAnthropic against a local stub of the Messages API: checks that the tools bind and that tool calls
and tool results round-trip with the pinned langchain-anthropic."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from langchain_anthropic import ChatAnthropic

import agent
import mock
from mollusk_tools import make_tools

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
            requests.append(body)
            msg = {
                "id": f"msg_{len(requests)}",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 10},
                **REPLIES[len(requests) - 1],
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


def test_chat_anthropic_round_trip():
    requests = []
    server = _serve(requests)
    try:
        model = ChatAnthropic(
            model=agent.MODEL,
            max_tokens=16000,
            api_key="sk-test",
            base_url=f"http://127.0.0.1:{server.server_port}",
            max_retries=0,
        )
        out = agent.run_agent("Where is 10 Main St, Springfield, ZZ 00001?", model, make_tools(mock.mock_http()))
    finally:
        server.shutdown()
    assert out == "It is at 30.000203, -139.998951."
    first, second = requests
    assert first["model"] == "claude-opus-5-5"
    assert "temperature" not in first
    assert {t["name"] for t in first["tools"]} == {"geocode", "reverse_geocode", "get_parcel"}
    assert first["tools"][1]["input_schema"]["required"] == ["lat", "lon"]
    result = second["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_1"
    assert json.loads(result["content"])["code"] == "OK"
