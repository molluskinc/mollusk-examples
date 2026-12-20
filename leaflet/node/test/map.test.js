// The page's describe(): a marker only with coordinates, and the precision said plainly.
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { describe } = require("../../public/map.js");

test("rooftop: a marker, exact", () => {
  const d = describe({ code: "OK", accuracy: "rooftop", lat: 30.000203, lon: -139.998951, formatted: "10 Main St, Springfield, ZZ 00001" });
  assert.equal(d.marker, true);
  assert.equal(d.approximate, false);
  assert.equal(d.zoom, 17);
  assert.equal(d.label, "10 Main St, Springfield, ZZ 00001 — Rooftop");
});

test("a ZIP centre: a marker, labelled approximate", () => {
  const d = describe({ code: "APPROXIMATE", accuracy: "zip", lat: 30.01, lon: -139.99, formatted: "Springfield, ZZ 00001" });
  assert.equal(d.marker, true);
  assert.equal(d.approximate, true);
  assert.match(d.label, /Approximate: ZIP code centre/);
  assert.match(d.message, /approximately/);
});

test("no match, ambiguous, no coordinates, an error: no marker", () => {
  for (const a of [{ code: "NO_MATCH" }, { code: "AMBIGUOUS" }, { code: "OK", accuracy: "rooftop" }, { error: "x" }, null]) {
    const d = describe(a);
    assert.equal(d.marker, false, JSON.stringify(a));
    assert.ok(d.message);
  }
  assert.equal(describe({ error: "x" }).error, true);
  assert.match(describe({ code: "NO_MATCH" }).message, /No location/);
});
