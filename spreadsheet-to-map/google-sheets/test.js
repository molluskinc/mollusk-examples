// node google-sheets/test.js: the pure parts of Code.gs (no Google services).
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const src = fs.readFileSync(path.join(__dirname, "Code.gs"), "utf8");
const m = { exports: {} };
new Function("module", src)(m);
const { item, cells, GEO } = m.exports;
const header = ["id", "name", "facility_type", "address", "city", "state", "zip"];
const col = n => header.indexOf(n);
assert.deepStrictEqual(item(["pf-0001", "Seward Post Office", "post_office", "507 Madison Avenue", "Seward", "AK", 99664], col),
  { id: "pf-0001", street: "507 Madison Avenue", city: "Seward", state: "AK", zip: "99664" });
const one = ["id", "address"];
assert.deepStrictEqual(item([7, "1 Example St, Town, ZZ 00001"], n => one.indexOf(n)), { id: "7", address: "1 Example St, Town, ZZ 00001" });
assert.strictEqual(cells({ code: "OK", accuracy: "rooftop", lat: 1, lon: 2, confidence: 0.9, address: { formatted: "A" } }).length, GEO.length);
assert.deepStrictEqual(cells({ code: "NO_MATCH", confidence: 0 }).slice(2, 4), ["", ""]);
assert.strictEqual(cells({ error: { code: "bad_request", message: "x" } })[6], "bad_request: x");
assert.strictEqual(cells(undefined)[6], "not sent: no address");
console.log("google-sheets: ok");
