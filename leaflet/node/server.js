// The page's server, in Node with Express. It serves ../public with your publishable key in the page, and
// GET /api/geocode?candidate_id=... asks the Mollusk API for the point with your SECRET key, which never
// leaves this server. Run: cp ../.env.example ../.env, fill it in, npm install, npm start.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const express = require("express");

try {
  process.loadEnvFile(path.join(__dirname, "..", ".env"));
} catch {
  // no .env: the environment is used as it is
}

const PUBLIC = path.join(__dirname, "..", "public");
const PLACEHOLDER = "mgk_pub_YOUR_PUBLISHABLE_KEY";

// answerOf keeps what the page needs from the API's answer: never the whole body, never a key.
function answerOf(body) {
  const r = (body && body.result) || {};
  const a = { code: r.code || "", accuracy: r.accuracy || "", formatted: (r.address && r.address.formatted) || "" };
  if (typeof r.lat === "number" && typeof r.lon === "number") Object.assign(a, { lat: r.lat, lon: r.lon });
  return a;
}

function app(env = process.env, fetchFn = fetch) {
  const secret = env.MOLLUSK_SECRET_KEY || "";
  const pub = env.MOLLUSK_PUBLISHABLE_KEY || "";
  const api = (env.MOLLUSK_API_URL || "https://geocoder.mollusk.io").replace(/\/+$/, "");
  if (pub && !/^mgk_pub_[A-Za-z0-9_-]+$/.test(pub)) throw new Error("MOLLUSK_PUBLISHABLE_KEY must be a publishable key (mgk_pub_...)");
  if (secret.startsWith("mgk_pub_")) throw new Error("MOLLUSK_SECRET_KEY must be a secret key, not a publishable one");
  const page = fs.readFileSync(path.join(PUBLIC, "index.html"), "utf8").replace(PLACEHOLDER, pub || PLACEHOLDER);

  const a = express();
  a.disable("x-powered-by");
  a.use((req, res, next) => {
    res.set("Content-Security-Policy", [
      "default-src 'self'",
      "script-src 'self' https://unpkg.com https://geocoder.mollusk.io",
      "style-src 'self' https://unpkg.com https://geocoder.mollusk.io",
      "img-src 'self' data: https://tile.openstreetmap.org https://unpkg.com",
      "connect-src 'self' https://geocoder.mollusk.io",
      "frame-ancestors 'none'",
    ].join("; "));
    res.set("Referrer-Policy", "strict-origin-when-cross-origin"); // tile and autocomplete servers see your origin
    next();
  });
  a.get("/", (req, res) => res.type("html").send(page));
  a.use(express.static(PUBLIC, { index: false }));

  a.get("/api/geocode", async (req, res) => {
    const id = req.query.candidate_id;
    if (typeof id !== "string" || !id || id.length > 512 || /\s/.test(id)) {
      return res.status(400).json({ error: "Send one candidate_id, as the autocomplete gave it." });
    }
    if (!secret) return res.status(500).json({ error: "MOLLUSK_SECRET_KEY is not set on the server." });
    let r;
    try {
      r = await fetchFn(api + "/v1/geocode?candidate_id=" + encodeURIComponent(id), {
        headers: { Authorization: "Bearer " + secret },
        signal: AbortSignal.timeout(10000),
      });
    } catch {
      return res.status(502).json({ error: "The geocoding service didn't answer." });
    }
    if (r.status === 429) {
      res.set("Retry-After", r.headers.get("Retry-After") || "1");
      return res.status(429).json({ error: "Too many lookups just now. Try again in a moment." });
    }
    if (!r.ok) {
      // A 401 means the secret key is wrong: say so in your server's log, not to the visitor.
      console.error("geocode: the API answered", r.status);
      return res.status(502).json({ error: "The geocoding service refused the lookup." });
    }
    res.json(answerOf(await r.json()));
  });
  return a;
}

module.exports = { app, answerOf };

if (require.main === module) {
  const port = Number(process.env.PORT || 8000);
  app().listen(port, "127.0.0.1", () => console.log("http://localhost:" + port));
}
