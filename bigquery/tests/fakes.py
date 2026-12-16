import json


class FakeApi:
    """Answers POST /v1/geocode/bulk like the API. script: list of (status, headers, body) to answer first."""

    def __init__(self, rate=10, script=None):
        self.rate = rate
        self.script = list(script or [])
        self.calls = []

    def __call__(self, url, headers, body):
        payload = json.loads(body)
        self.calls.append({"url": url, "headers": headers, "payload": payload})
        if self.script:
            status, hdrs, data = self.script.pop(0)
            return status, hdrs, json.dumps(data).encode()
        res = []
        for i, it in enumerate(payload["addresses"]):
            if "NOMATCH" in it.get("address", ""):
                res.append(
                    {"index": i, "id": it["id"], "code": "NO_MATCH", "confidence": 0, "notes": ["unknown_street"]}
                )
            else:
                res.append(
                    {
                        "index": i,
                        "id": it["id"],
                        "code": "OK",
                        "accuracy": "rooftop",
                        "lat": 30.0,
                        "lon": -97.0,
                        "confidence": 0.9,
                        "address": {"formatted": it.get("address", "").upper()},
                    }
                )
        body = {
            "request_id": "r",
            "results": res,
            "data_version": "2026m12d",
            "code_version": "0",
            "attribution": ["Public parcel, building footprint and address data"],
        }
        return 200, {"x-ratelimit-limit": str(self.rate), "x-quota-remaining": "1000"}, json.dumps(body).encode()


class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.slept.append(s)
        self.now += s
