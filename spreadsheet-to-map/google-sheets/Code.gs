// Geocode the rows of the active sheet with Mollusk Geocoder's bulk endpoint, up to 1,000 rows a call.
//
// The sheet's first row names the columns. It needs `id` and either `address` with `city`, `state`, `zip`
// (as in data/public_facilities.csv) or a one-line `address`. The script adds the columns geo_code,
// geo_accuracy, geo_lat, geo_lon, geo_confidence, geo_matched_address and geo_error after the last column, and
// leaves the coordinates empty for a row without a point (its code or error says why).
//
// Your key: Extensions > Apps Script > Project Settings > Script properties, add MOLLUSK_API_KEY. It stays out of
// the code and out of the sheet's cells. Each answered row is one record of your plan.
const MOLLUSK_BULK = "https://geocoder.mollusk.io/v1/geocode/bulk";
const GEO = ["geo_code", "geo_accuracy", "geo_lat", "geo_lon", "geo_confidence", "geo_matched_address", "geo_error"];

function onOpen() {
  SpreadsheetApp.getUi().createMenu("Mollusk").addItem("Geocode rows", "geocodeRows").addToUi();
}

function geocodeRows() {
  const key = PropertiesService.getScriptProperties().getProperty("MOLLUSK_API_KEY");
  if (!key) throw new Error("Add the script property MOLLUSK_API_KEY first (Project Settings > Script properties).");
  const sheet = SpreadsheetApp.getActiveSheet();
  const values = sheet.getDataRange().getValues();
  let header = values[0].map(String);
  let start = header.indexOf("geo_code");
  if (start < 0) {
    start = header.length;
    sheet.getRange(1, start + 1, 1, GEO.length).setValues([GEO]);
  }
  header = header.slice(0, start);
  const col = name => header.indexOf(name);
  if (col("id") < 0 || col("address") < 0) throw new Error("The first row needs the columns id and address.");
  const rows = values.slice(1);
  for (let from = 0; from < rows.length; from += 1000) {
    const chunk = rows.slice(from, from + 1000);
    const items = chunk.map(r => item(r, col));
    const byId = {};
    let pending = items.filter(x => x.street || x.address);
    for (let attempt = 0; attempt < 2 && pending.length; attempt++) {
      const retry = [];
      for (const r of send(key, pending)) {
        if (r.error && (r.error.code === "not_answered" || r.error.code === "internal") && attempt === 0) {
          retry.push(pending[r.index]);
        } else {
          byId[r.id] = r;
        }
      }
      pending = retry;
    }
    const out = items.map(x => cells(byId[x.id]));
    sheet.getRange(from + 2, start + 1, out.length, GEO.length).setValues(out);
  }
}

function item(r, col) {
  const x = { id: String(r[col("id")]) };
  const address = String(r[col("address")] || "").trim();
  if (col("city") >= 0 || col("zip") >= 0) {
    x.street = address;
    for (const k of ["city", "state", "zip"]) if (col(k) >= 0 && String(r[col(k)]).trim()) x[k] = String(r[col(k)]).trim();
  } else {
    x.address = address;
  }
  return x;
}

function cells(r) {
  if (!r) return ["", "", "", "", "", "", "not sent: no address"];
  if (r.error) return ["", "", "", "", "", "", r.error.code + ": " + r.error.message];
  const point = r.code === "OK" || r.code === "APPROXIMATE";
  return [r.code, r.accuracy || "", point ? r.lat : "", point ? r.lon : "", r.confidence,
    point && r.address ? r.address.formatted || "" : "", ""];
}

function send(key, items) {
  for (let attempt = 0; attempt < 10; attempt++) {
    const resp = UrlFetchApp.fetch(MOLLUSK_BULK, {
      method: "post",
      contentType: "application/json",
      headers: { Authorization: "Bearer " + key },
      payload: JSON.stringify({ addresses: items }),
      muteHttpExceptions: true,
    });
    const status = resp.getResponseCode();
    if (status === 429 || status === 503) {
      Utilities.sleep(1000 * Number(resp.getHeaders()["Retry-After"] || 5));
      continue;
    }
    const body = JSON.parse(resp.getContentText());
    if (status !== 200) throw new Error(body.error.code + ": " + body.error.message);
    return body.results;
  }
  throw new Error("rate_limited: try again in a minute");
}

if (typeof module !== "undefined") module.exports = { item, cells, GEO };
