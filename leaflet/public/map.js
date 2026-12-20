// The page's script: the widget suggests addresses as the visitor types; on a pick, this asks YOUR server
// (GET /api/geocode?candidate_id=...) for the point, and puts a marker on the map only when there is one.
"use strict";

// Accuracy values that are a point for the address itself; anything else is approximate.
const EXACT = { rooftop: "Rooftop", address_point: "Address point", parcel: "Parcel centre" };
const APPROX = { range: "between known house numbers", street: "on the street", zip: "ZIP code centre", city: "city centre" };

// describe turns your server's answer into what the page shows: a marker (or none), its label and a message.
function describe(a) {
  if (!a || a.error) return { marker: false, message: "The address service didn't answer. Try again in a minute.", error: true };
  if (a.code === "NO_MATCH") return { marker: false, message: "No location found for this address." };
  if (a.code === "AMBIGUOUS") return { marker: false, message: "More than one place matches. Pick a more complete suggestion." };
  if (typeof a.lat !== "number" || typeof a.lon !== "number") return { marker: false, message: "No coordinates for this address." };
  const exact = Object.prototype.hasOwnProperty.call(EXACT, a.accuracy);
  const precision = exact ? EXACT[a.accuracy] : "Approximate: " + (APPROX[a.accuracy] || a.accuracy || "unknown");
  return {
    marker: true,
    lat: a.lat,
    lon: a.lon,
    approximate: !exact,
    zoom: exact ? 17 : a.accuracy === "city" ? 11 : a.accuracy === "zip" ? 13 : 15,
    label: (a.formatted ? a.formatted + " — " : "") + precision,
    message: exact ? "Found." : "Found, approximately: the point is not the building itself.",
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { describe };
} else {
  const status = document.getElementById("status");
  const say = (text, error) => {
    status.textContent = text;
    status.className = error ? "error" : "";
  };
  const map = L.map("map").setView([39.8, -98.6], 4);
  // OpenStreetMap's own tiles, with the attribution their tile usage policy asks for. They are for light use:
  // for a production site, use a tile provider or your own tiles (see the README).
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  let marker = null;

  const input = document.getElementById("address");
  input.addEventListener("mollusk:select", async (e) => {
    const id = e.detail.candidate_id;
    if (marker) marker.remove();
    marker = null;
    say("Finding it on the map…");
    let answer = null;
    try {
      const r = await fetch("/api/geocode?candidate_id=" + encodeURIComponent(id));
      answer = await r.json();
    } catch {
      answer = null; // the network: describe() says the service didn't answer
    }
    const d = describe(answer);
    say(d.message, d.error);
    if (!d.marker) return;
    marker = L.marker([d.lat, d.lon], { title: d.label, alt: d.label }).addTo(map).bindPopup(d.label).openPopup();
    map.setView([d.lat, d.lon], d.zoom);
  });
  input.addEventListener("mollusk:error", (e) => {
    const code = e.detail && e.detail.code;
    say(code === "origin_not_allowed" ? "This page's origin is not allowed on the publishable key. Add it on your dashboard."
      : "Suggestions are not available just now.", true);
  });
  document.getElementById("search").addEventListener("submit", (e) => e.preventDefault());
}
