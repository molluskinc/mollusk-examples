"""The Flask server against a stand-in API that answers from ../fixtures/answers.json: no real call, no real key."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app  # noqa: E402

ANSWERS = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "answers.json").read_text())
KEY = "mgk_test_secret_for_tests"
PUB = "mgk_pub_example_for_tests"


@pytest.fixture
def mock_api():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            seen.append({"path": u.path, "query": q, "auth": self.headers.get("Authorization", "")})
            cid = q.get("candidate_id", "")
            status, body, extra = 200, None, {}
            if self.headers.get("Authorization") != "Bearer " + KEY:
                status, body = 401, {"error": {"code": "invalid_key", "message": "Send a valid key"}}
            elif cid == "c_down":
                status, body = 503, {"error": {"code": "not_ready"}}
            elif cid == "c_busy":
                status, body, extra = 429, {"error": {"code": "rate_limited"}}, {"Retry-After": "2"}
            elif cid in ANSWERS and not cid.startswith("_"):
                body = ANSWERS[cid]
            else:
                status, body = 400, {"error": {"code": "bad_request"}}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for k, v in extra.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", seen
    srv.shutdown()


def client(url, **env):
    base = {"MOLLUSK_SECRET_KEY": KEY, "MOLLUSK_PUBLISHABLE_KEY": PUB, "MOLLUSK_API_URL": url}
    return create_app({**base, **env}).test_client()


def test_page_has_the_publishable_key_only(mock_api):
    c = client(mock_api[0])
    r = c.get("/")
    assert r.status_code == 200
    text = r.get_data(as_text=True)
    assert f'data-mollusk-key="{PUB}"' in text and KEY not in text
    assert "connect-src 'self' https://geocoder.mollusk.io" in r.headers["Content-Security-Policy"]
    assert c.get("/map.js").status_code == 200 and c.get("/style.css").status_code == 200
    assert c.get("/app.py").status_code == 404


def test_rooftop(mock_api):
    url, seen = mock_api
    r = client(url).get("/api/geocode?candidate_id=c_rooftop")
    assert r.status_code == 200
    assert r.get_json() == {
        "code": "OK",
        "accuracy": "rooftop",
        "formatted": "10 Main St, Springfield, ZZ 00001",
        "lat": 30.000203,
        "lon": -139.998951,
    }
    assert seen == [{"path": "/v1/geocode", "query": {"candidate_id": "c_rooftop"}, "auth": "Bearer " + KEY}]
    assert KEY not in r.get_data(as_text=True)


def test_approximate_ambiguous_no_match(mock_api):
    c = client(mock_api[0])
    assert c.get("/api/geocode?candidate_id=c_zip").get_json() == {
        "code": "APPROXIMATE",
        "accuracy": "zip",
        "formatted": "Springfield, ZZ 00001",
        "lat": 30.01,
        "lon": -139.99,
    }
    for cid, code in [("c_ambiguous", "AMBIGUOUS"), ("c_nomatch", "NO_MATCH")]:
        assert c.get("/api/geocode?candidate_id=" + cid).get_json() == {"code": code, "accuracy": "", "formatted": ""}


def test_bad_input_and_refusals(mock_api):
    url, seen = mock_api
    c = client(url)
    bad = ["", "?candidate_id=", "?candidate_id=a%20b", "?candidate_id=a&candidate_id=b", "?candidate_id=" + "x" * 513]
    for q in bad:
        assert c.get("/api/geocode" + q).status_code == 400, q
    assert seen == []
    assert c.get("/api/geocode?candidate_id=c_down").status_code == 502
    busy = c.get("/api/geocode?candidate_id=c_busy")
    assert busy.status_code == 429 and busy.headers["Retry-After"] == "2"


def test_wrong_secret_key_is_not_shown(mock_api):
    r = client(mock_api[0], MOLLUSK_SECRET_KEY="mgk_live_wrong").get("/api/geocode?candidate_id=c_rooftop")
    text = r.get_data(as_text=True)
    assert r.status_code == 502 and "mgk_live_wrong" not in text and "valid key" not in text


def test_wrong_kinds_of_key():
    with pytest.raises(ValueError, match="publishable"):
        create_app({"MOLLUSK_PUBLISHABLE_KEY": "mgk_live_secret"})
    with pytest.raises(ValueError, match="secret key"):
        create_app({"MOLLUSK_SECRET_KEY": "mgk_pub_x"})
