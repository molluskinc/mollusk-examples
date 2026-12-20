"""The page's server, in Python with Flask: the same as ../node/server.js.

It serves ../public with your publishable key in the page, and GET /api/geocode?candidate_id=... asks the
Mollusk API for the point with your SECRET key, which never leaves this server.
Run: cp ../.env.example ../.env, fill it in, pip install -r requirements.txt, python app.py.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
PLACEHOLDER = "mgk_pub_YOUR_PUBLISHABLE_KEY"
CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' https://unpkg.com https://geocoder.mollusk.io",
        "style-src 'self' https://unpkg.com https://geocoder.mollusk.io",
        "img-src 'self' data: https://tile.openstreetmap.org https://unpkg.com",
        "connect-src 'self' https://geocoder.mollusk.io",
        "frame-ancestors 'none'",
    ]
)


def load_env(path: Path) -> None:
    """Reads KEY=value lines of a .env file into the environment, without overriding what is set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def answer_of(body: dict) -> dict:
    """What the page needs from the API's answer: never the whole body, never a key."""
    r = (body or {}).get("result") or {}
    formatted = (r.get("address") or {}).get("formatted", "")
    a = {"code": r.get("code", ""), "accuracy": r.get("accuracy", ""), "formatted": formatted}
    if isinstance(r.get("lat"), (int, float)) and isinstance(r.get("lon"), (int, float)):
        a.update(lat=r["lat"], lon=r["lon"])
    return a


def create_app(env=None) -> Flask:
    env = os.environ if env is None else env
    secret = env.get("MOLLUSK_SECRET_KEY", "")
    pub = env.get("MOLLUSK_PUBLISHABLE_KEY", "")
    api = env.get("MOLLUSK_API_URL", "https://geocoder.mollusk.io").rstrip("/")
    if pub and not re.fullmatch(r"mgk_pub_[A-Za-z0-9_-]+", pub):
        raise ValueError("MOLLUSK_PUBLISHABLE_KEY must be a publishable key (mgk_pub_...)")
    if secret.startswith("mgk_pub_"):
        raise ValueError("MOLLUSK_SECRET_KEY must be a secret key, not a publishable one")
    page = (PUBLIC / "index.html").read_text().replace(PLACEHOLDER, pub or PLACEHOLDER)

    app = Flask(__name__, static_folder=None)

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return resp

    @app.get("/")
    def index():
        return Response(page, mimetype="text/html")

    @app.get("/<any('map.js', 'style.css'):name>")
    def static_file(name):
        return send_from_directory(PUBLIC, name)

    @app.get("/api/geocode")
    def geocode():
        ids = request.args.getlist("candidate_id")
        if len(ids) != 1 or not ids[0] or len(ids[0]) > 512 or re.search(r"\s", ids[0]):
            return jsonify(error="Send one candidate_id, as the autocomplete gave it."), 400
        if not secret:
            return jsonify(error="MOLLUSK_SECRET_KEY is not set on the server."), 500
        url = api + "/v1/geocode?" + urllib.parse.urlencode({"candidate_id": ids[0]})
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + secret})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return jsonify(answer_of(json.load(r)))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                resp = jsonify(error="Too many lookups just now. Try again in a moment.")
                resp.headers["Retry-After"] = e.headers.get("Retry-After", "1")
                return resp, 429
            # A 401 means the secret key is wrong: say so in your server's log, not to the visitor.
            app.logger.error("geocode: the API answered %s", e.code)
            return jsonify(error="The geocoding service refused the lookup."), 502
        except (urllib.error.URLError, TimeoutError, ValueError):
            return jsonify(error="The geocoding service didn't answer."), 502

    return app


if __name__ == "__main__":
    load_env(HERE.parent / ".env")
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
