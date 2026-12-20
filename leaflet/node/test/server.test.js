// The Express server against the mock API (test/mock_api.js, fixtures/answers.json): no real call, no real key.
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const mock = require("../../test/mock_api.js");
const { app } = require("../server.js");

const PUB = "mgk_pub_example_for_tests";

async function rig(t, env = {}) {
  const m = await mock.start();
  const server = await new Promise((resolve) => {
    const s = app({ MOLLUSK_SECRET_KEY: mock.KEY, MOLLUSK_PUBLISHABLE_KEY: PUB, MOLLUSK_API_URL: m.url, ...env }).listen(0, "127.0.0.1", () => resolve(s));
  });
  t.after(() => {
    server.close();
    m.server.close();
  });
  const base = "http://127.0.0.1:" + server.address().port;
  const get = async (p) => {
    const r = await fetch(base + p);
    const text = await r.text();
    return { status: r.status, headers: r.headers, text, json: () => JSON.parse(text) };
  };
  return { get, m };
}

test("the page carries the publishable key, never the secret one", async (t) => {
  const { get } = await rig(t);
  const r = await get("/");
  assert.equal(r.status, 200);
  assert.match(r.text, new RegExp('data-mollusk-key="' + PUB + '"'));
  assert.ok(!r.text.includes(mock.KEY));
  assert.match(r.headers.get("content-security-policy"), /connect-src 'self' https:\/\/geocoder\.mollusk\.io/);
  for (const p of ["/map.js", "/style.css"]) assert.equal((await get(p)).status, 200, p);
});

test("a rooftop pick: the point, its precision, and nothing else of the API's answer", async (t) => {
  const { get, m } = await rig(t);
  const r = await get("/api/geocode?candidate_id=c_rooftop");
  assert.equal(r.status, 200);
  assert.deepEqual(r.json(), { code: "OK", accuracy: "rooftop", formatted: "10 Main St, Springfield, ZZ 00001", lat: 30.000203, lon: -139.998951 });
  assert.equal(m.seen[0].path, "/v1/geocode");
  assert.equal(m.seen[0].query.candidate_id, "c_rooftop");
  assert.equal(m.seen[0].auth, "Bearer " + mock.KEY);
  assert.ok(!r.text.includes(mock.KEY));
});

test("approximate, ambiguous and no match", async (t) => {
  const { get } = await rig(t);
  assert.deepEqual((await get("/api/geocode?candidate_id=c_zip")).json(), { code: "APPROXIMATE", accuracy: "zip", formatted: "Springfield, ZZ 00001", lat: 30.01, lon: -139.99 });
  assert.deepEqual((await get("/api/geocode?candidate_id=c_ambiguous")).json(), { code: "AMBIGUOUS", accuracy: "", formatted: "" });
  assert.deepEqual((await get("/api/geocode?candidate_id=c_nomatch")).json(), { code: "NO_MATCH", accuracy: "", formatted: "" });
});

test("bad input never reaches the API; its refusals become the server's", async (t) => {
  const { get, m } = await rig(t);
  for (const p of ["/api/geocode", "/api/geocode?candidate_id=", "/api/geocode?candidate_id=a%20b", "/api/geocode?candidate_id=" + "x".repeat(513)]) {
    assert.equal((await get(p)).status, 400, p);
  }
  assert.equal(m.seen.length, 0);
  assert.equal((await get("/api/geocode?candidate_id=c_down")).status, 502);
  const busy = await get("/api/geocode?candidate_id=c_busy");
  assert.equal(busy.status, 429);
  assert.equal(busy.headers.get("retry-after"), "2");
});

test("a wrong secret key: the visitor sees a refusal, not the key or the API's message", async (t) => {
  const { get } = await rig(t, { MOLLUSK_SECRET_KEY: "mgk_live_wrong" });
  const orig = console.error;
  console.error = () => {};
  t.after(() => (console.error = orig));
  const r = await get("/api/geocode?candidate_id=c_rooftop");
  assert.equal(r.status, 502);
  assert.ok(!r.text.includes("mgk_live_wrong") && !r.text.includes("valid key"));
});

test("keys of the wrong kind are refused at start", () => {
  assert.throws(() => app({ MOLLUSK_PUBLISHABLE_KEY: "mgk_live_secret" }), /publishable/);
  assert.throws(() => app({ MOLLUSK_SECRET_KEY: "mgk_pub_x" }), /secret key/);
});
