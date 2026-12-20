// A stand-in for the Mollusk API in tests: GET /v1/geocode?candidate_id= answers from fixtures/answers.json.
// c_down answers 503, c_busy 429; a wrong or missing key 401. Nothing here calls the real API.
"use strict";
const http = require("node:http");
const path = require("node:path");
const answers = require(path.join(__dirname, "..", "fixtures", "answers.json"));

const KEY = "mgk_test_secret_for_tests";

function start(port = 0) {
  const seen = [];
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, "http://mock");
    seen.push({ path: u.pathname, query: Object.fromEntries(u.searchParams), auth: req.headers.authorization || "" });
    res.setHeader("Content-Type", "application/json");
    if (req.headers.authorization !== "Bearer " + KEY) {
      res.statusCode = 401;
      return res.end('{"error":{"code":"invalid_key","message":"Send a valid key"}}');
    }
    const id = u.searchParams.get("candidate_id");
    if (u.pathname !== "/v1/geocode" || !id) {
      res.statusCode = 400;
      return res.end('{"error":{"code":"bad_request"}}');
    }
    if (id === "c_down") {
      res.statusCode = 503;
      return res.end('{"error":{"code":"not_ready"}}');
    }
    if (id === "c_busy") {
      res.statusCode = 429;
      res.setHeader("Retry-After", "2");
      return res.end('{"error":{"code":"rate_limited"}}');
    }
    const a = answers[id];
    if (!a || id.startsWith("_")) {
      res.statusCode = 400;
      return res.end('{"error":{"code":"bad_request","message":"candidate_id cannot be read."}}');
    }
    res.end(JSON.stringify(a));
  });
  return new Promise((resolve) =>
    server.listen(port, "127.0.0.1", () => resolve({ server, url: "http://127.0.0.1:" + server.address().port, seen, key: KEY })),
  );
}

module.exports = { start, KEY };

if (require.main === module) {
  start(Number(process.argv[2] || 18090)).then((m) => console.log("mock API at " + m.url + ", key " + m.key));
}
