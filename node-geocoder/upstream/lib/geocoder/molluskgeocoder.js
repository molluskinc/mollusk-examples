'use strict';

const util = require('util');
const AbstractGeocoder = require('./abstractgeocoder');
const HttpError = require('../error/httperror.js');

const DEFAULT_HOST = 'https://geocoder.mollusk.io';
const MAX_BULK = 1000;

// Fields of GeocodeRequest that a geocode() object may carry, by their
// node-geocoder name. Anything else in the object is not sent.
const QUERY_FIELDS = {
  address: 'address',
  street: 'street',
  unit: 'unit',
  city: 'city',
  county: 'county',
  state: 'state',
  zipcode: 'zip',
  zip: 'zip',
  candidateId: 'candidate_id'
};

/**
 * Constructor
 *
 * Mollusk Geocoder: forward and reverse geocoding of US addresses.
 * https://geocoder.mollusk.io/docs
 *
 * @param <object> httpAdapter Http Adapter
 * @param <object> options     Options (apiKey, host, insideParcel)
 */
const MolluskGeocoder = function MolluskGeocoder(httpAdapter, options) {
  this.supportIPv4 = false;
  this.supportIPv6 = false;
  this.supportAddress = true;

  MolluskGeocoder.super_.call(this, httpAdapter, options);

  if (!this.options.apiKey || this.options.apiKey == 'undefined') {
    throw new Error(this.constructor.name + ' needs an apiKey');
  }
  if (!httpAdapter.supportsHttps()) {
    throw new Error('You must use https http adapter');
  }
  this._endpoint = (this.options.host || DEFAULT_HOST).replace(/\/+$/, '');
};

util.inherits(MolluskGeocoder, AbstractGeocoder);

/**
 * POST a JSON body. The key goes in the Authorization header, never in the URL.
 */
MolluskGeocoder.prototype._post = function (path, body) {
  const options = {
    headers: {
      authorization: 'Bearer ' + this.options.apiKey,
      'content-type': 'application/json',
      accept: 'application/json'
    },
    redirect: 'manual',
    body: JSON.stringify(body)
  };
  return new Promise((resolve, reject) => {
    this.httpAdapter.post(this._endpoint + path, {}, options, (err, response) => {
      if (err) {
        return reject(err);
      }
      resolve(response);
    });
  }).then(async response => {
    const text = await response.text();
    let json = null;
    try {
      json = JSON.parse(text);
    } catch (e) {
      // a 502 or 504 from the load balancer may not be JSON
    }
    if (response.status !== 200) {
      const error = json && json.error ? json.error : {};
      throw new HttpError(
        'Mollusk Geocoder: ' + (error.message || 'HTTP ' + response.status),
        {
          code: response.status,
          errorCode: error.code,
          requestId: error.request_id,
          retryAfter: response.headers && response.headers.get ? response.headers.get('retry-after') : undefined
        }
      );
    }
    if (!json) {
      throw new HttpError('Mollusk Geocoder: the answer was not JSON', { code: response.status });
    }
    return json;
  });
};

MolluskGeocoder.prototype._toRequest = function (value) {
  if (typeof value !== 'object') {
    return { address: String(value) };
  }
  const request = {};
  Object.keys(QUERY_FIELDS).forEach(name => {
    if (value[name] !== undefined && value[name] !== null && value[name] !== '') {
      request[QUERY_FIELDS[name]] = String(value[name]);
    }
  });
  return request;
};

/**
 * Geocode
 * @param <string|object> value    Address, or an object with address or
 *                                 street, unit, city, county, state, zipcode
 * @param <function>      callback Callback method
 */
MolluskGeocoder.prototype._geocode = function (value, callback) {
  return this._post('/v1/geocode', this._toRequest(value))
    .then(json => this._formatAnswerList(json.result, json))
    .then(results => callback(false, results), err => callback(err));
};

/**
 * Reverse geocoding
 * @param {lat:<number>,lon:<number>}  lat: Latitude, lon: Longitude
 * @param <function> callback Callback method
 */
MolluskGeocoder.prototype._reverse = function (query, callback) {
  const body = { lat: Number(query.lat), lon: Number(query.lon) };
  const insideParcel = query.insideParcel !== undefined ? query.insideParcel : this.options.insideParcel;
  if (insideParcel) {
    body.inside_parcel = true;
  }
  return this._post('/v1/reverse', body)
    .then(json => this._formatAnswerList(json.result, json))
    .then(results => callback(false, results), err => callback(err));
};

/**
 * Batch geocode with POST /v1/geocode/bulk, 1,000 addresses a call.
 * Calls back with one { error, value } for each input, as other providers do.
 */
MolluskGeocoder.prototype._batchGeocode = function (values, callback) {
  const chunks = [];
  for (let i = 0; i < values.length; i += MAX_BULK) {
    chunks.push(values.slice(i, i + MAX_BULK));
  }
  const run = async () => {
    const out = [];
    for (const chunk of chunks) {
      const addresses = chunk.map((value, index) =>
        Object.assign({ id: index }, this._toRequest(value))
      );
      const json = await this._post('/v1/geocode/bulk', { addresses });
      const byIndex = {};
      json.results.forEach(item => {
        byIndex[item.index] = item;
      });
      chunk.forEach((value, index) => {
        const item = byIndex[index];
        if (!item) {
          out.push({ error: new Error('Mollusk Geocoder: no result for this item'), value: [] });
        } else if (item.error) {
          out.push({
            error: new HttpError('Mollusk Geocoder: ' + item.error.message, { errorCode: item.error.code }),
            value: []
          });
        } else {
          out.push({ error: null, value: this._formatAnswerList(item, json) });
        }
      });
    }
    return out;
  };
  run().then(data => callback(null, data), err => callback(err));
};

/**
 * An answer as a list of results: one result when it has a point, none when
 * it has not (NO_MATCH, AMBIGUOUS, UNSUPPORTED, BAD_ADDRESS). The full answer
 * stays in results.raw.
 */
MolluskGeocoder.prototype._formatAnswerList = function (answer, json) {
  const results = [];
  if (answer && (answer.code === 'OK' || answer.code === 'APPROXIMATE') && typeof answer.lat === 'number') {
    results.push(this._formatResult(answer, json));
  }
  results.raw = json;
  return results;
};

MolluskGeocoder.prototype._formatResult = function (answer, json) {
  const address = answer.address || {};
  return {
    latitude: answer.lat,
    longitude: answer.lon,
    formattedAddress: address.formatted || null,
    country: 'United States',
    countryCode: 'US',
    city: address.city || null,
    state: address.state || null,
    zipcode: address.zip || null,
    streetName: address.street || null,
    streetNumber: address.house_number || null,
    administrativeLevels: address.state ? { level1short: address.state } : {},
    extra: {
      code: answer.code,
      accuracy: answer.accuracy || null,
      confidence: answer.confidence,
      countyFips: answer.county_fips || null,
      parcelId: answer.parcel_id || null,
      molluskParcelId: answer.mollusk_parcel_id || null,
      unit: address.unit || null,
      distance: answer.distance_m,
      notes: answer.notes || [],
      corrections: answer.corrections || [],
      attribution: json && json.attribution ? json.attribution : []
    }
  };
};

module.exports = MolluskGeocoder;
