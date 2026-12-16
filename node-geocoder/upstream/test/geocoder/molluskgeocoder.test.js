(function () {
  var chai = require('chai'),
    should = chai.should(),
    expect = chai.expect,
    sinon = require('sinon');

  var MolluskGeocoder = require('../../lib/geocoder/molluskgeocoder.js');
  var GeocoderFactory = require('../../lib/geocoderfactory.js');

  var ATTRIBUTION = ['Public parcel, building footprint and address data'];

  // A test key (mgk_test_...) answers from sample data in an invented state ZZ.
  var OK_ANSWER = {
    code: 'OK',
    accuracy: 'rooftop',
    lat: 30.000203,
    lon: -139.998951,
    confidence: 0.95,
    county_fips: '99001',
    parcel_id: '99001.12-0034',
    mollusk_parcel_id: 'mp_01jb2x',
    address: {
      house_number: '10',
      street: 'Main St',
      city: 'Springfield',
      state: 'ZZ',
      zip: '00001',
      formatted: '10 Main St, Springfield, ZZ 00001'
    },
    corrections: []
  };

  function response(status, body, headers) {
    return {
      status: status,
      headers: { get: function (k) { return (headers || {})[k.toLowerCase()] || null; } },
      text: function () { return Promise.resolve(typeof body === 'string' ? body : JSON.stringify(body)); }
    };
  }

  function adapterAnswering(status, body, headers) {
    return {
      supportsHttps: function () { return true; },
      calls: [],
      post: function (url, params, options, callback) {
        this.calls.push({ url: url, params: params, options: options });
        callback(false, response(status, body, headers));
      }
    };
  }

  describe('MolluskGeocoder', () => {
    describe('#constructor', () => {
      test('an http adapter must be set', () => {
        expect(function () {
          new MolluskGeocoder();
        }).to.throw(Error, 'MolluskGeocoder need an httpAdapter');
      });

      test('an apiKey must be set', () => {
        expect(function () {
          new MolluskGeocoder(adapterAnswering(200, {}));
        }).to.throw(Error, 'MolluskGeocoder needs an apiKey');
      });

      test('an https adapter must be used', () => {
        var adapter = adapterAnswering(200, {});
        adapter.supportsHttps = function () { return false; };
        expect(function () {
          new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });
        }).to.throw(Error, 'You must use https http adapter');
      });

      test('Should be an instance of MolluskGeocoder', () => {
        var geocoder = new MolluskGeocoder(adapterAnswering(200, {}), { apiKey: 'mgk_test_key' });
        geocoder.should.be.instanceof(MolluskGeocoder);
        geocoder.name.should.equal('mollusk');
      });

      test('the factory knows "mollusk"', () => {
        var geocoder = GeocoderFactory.getGeocoder('mollusk', { apiKey: 'mgk_test_key', insideParcel: true });
        geocoder._geocoder.should.be.instanceof(MolluskGeocoder);
        geocoder._geocoder.options.apiKey.should.equal('mgk_test_key');
        geocoder._geocoder.options.insideParcel.should.equal(true);
      });
    });

    describe('#geocode', () => {
      test('Should not accept IPv4', () => {
        var geocoder = new MolluskGeocoder(adapterAnswering(200, {}), { apiKey: 'mgk_test_key' });
        expect(function () {
          geocoder.geocode('127.0.0.1');
        }).to.throw(Error, 'MolluskGeocoder does not support geocoding IPv4');
      });

      test('Should not accept IPv6', () => {
        var geocoder = new MolluskGeocoder(adapterAnswering(200, {}), { apiKey: 'mgk_test_key' });
        expect(function () {
          geocoder.geocode('2001:0db8:0000:85a3:0000:0000:ac1f:8001');
        }).to.throw(Error, 'MolluskGeocoder does not support geocoding IPv6');
      });

      test('Should post the address with the key in the Authorization header', done => {
        var adapter = adapterAnswering(200, { request_id: 'r', result: OK_ANSWER, data_version: 'd', code_version: 'c', attribution: ATTRIBUTION });
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });

        geocoder.geocode('10 Main St, Springfield, ZZ 00001', function (err, results) {
          expect(err).to.equal(false);
          adapter.calls.length.should.equal(1);
          adapter.calls[0].url.should.equal('https://geocoder.mollusk.io/v1/geocode');
          adapter.calls[0].url.should.not.contain('mgk_');
          adapter.calls[0].params.should.deep.equal({});
          adapter.calls[0].options.headers.authorization.should.equal('Bearer mgk_test_key');
          JSON.parse(adapter.calls[0].options.body).should.deep.equal({ address: '10 Main St, Springfield, ZZ 00001' });

          results.length.should.equal(1);
          results[0].should.deep.equal({
            latitude: 30.000203,
            longitude: -139.998951,
            formattedAddress: '10 Main St, Springfield, ZZ 00001',
            country: 'United States',
            countryCode: 'US',
            city: 'Springfield',
            state: 'ZZ',
            zipcode: '00001',
            streetName: 'Main St',
            streetNumber: '10',
            administrativeLevels: { level1short: 'ZZ' },
            extra: {
              code: 'OK',
              accuracy: 'rooftop',
              confidence: 0.95,
              countyFips: '99001',
              parcelId: '99001.12-0034',
              molluskParcelId: 'mp_01jb2x',
              unit: null,
              distance: undefined,
              notes: [],
              corrections: [],
              attribution: ATTRIBUTION
            }
          });
          results.raw.result.should.deep.equal(OK_ANSWER);
          done();
        });
      });

      test('Should map an address object to the API fields', done => {
        var adapter = adapterAnswering(200, { request_id: 'r', result: OK_ANSWER, attribution: ATTRIBUTION });
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });

        geocoder.geocode({ street: '10 Main St', unit: 'Apt 4', city: 'Springfield', state: 'ZZ', zipcode: '00001', country: 'US', limit: 3 }, function (err) {
          expect(err).to.equal(false);
          JSON.parse(adapter.calls[0].options.body).should.deep.equal({
            street: '10 Main St', unit: 'Apt 4', city: 'Springfield', state: 'ZZ', zip: '00001'
          });
          done();
        });
      });

      test('Should return no result for NO_MATCH, with the answer in raw', done => {
        var answer = { code: 'NO_MATCH', confidence: 0, notes: ['unknown_city'], address: { street: 'Nowhere Rd' } };
        var geocoder = new MolluskGeocoder(adapterAnswering(200, { request_id: 'r', result: answer, attribution: ATTRIBUTION }), { apiKey: 'mgk_test_key' });

        geocoder.geocode('1 Nowhere Rd, Springfield, ZZ', function (err, results) {
          expect(err).to.equal(false);
          results.length.should.equal(0);
          results.raw.result.code.should.equal('NO_MATCH');
          done();
        });
      });

      test('Should call back an HttpError with the API error code', done => {
        var geocoder = new MolluskGeocoder(
          adapterAnswering(429, { error: { code: 'rate_limited', message: 'Over the rate.', request_id: 'abc' } }, { 'retry-after': '2' }),
          { apiKey: 'mgk_test_key' }
        );

        geocoder.geocode('10 Main St', function (err) {
          err.name.should.equal('HttpError');
          err.code.should.equal(429);
          err.errorCode.should.equal('rate_limited');
          err.requestId.should.equal('abc');
          err.retryAfter.should.equal('2');
          err.message.should.contain('Over the rate.');
          done();
        });
      });

      test('Should handle a body that is not JSON (load balancer 502)', done => {
        var geocoder = new MolluskGeocoder(adapterAnswering(502, '<html>Bad Gateway</html>'), { apiKey: 'mgk_test_key' });
        geocoder.geocode('10 Main St', function (err) {
          err.code.should.equal(502);
          err.message.should.contain('HTTP 502');
          done();
        });
      });
    });

    describe('through the factory and the fetch adapter', () => {
      test('Should send a POST with JSON and the Authorization header', async () => {
        var seen = [];
        var fakeFetch = function (url, init) {
          seen.push({ url: url, init: init });
          return Promise.resolve(response(200, { request_id: 'r', result: OK_ANSWER, attribution: ATTRIBUTION }));
        };
        var geocoder = GeocoderFactory.getGeocoder('mollusk', { apiKey: 'mgk_test_key', fetch: fakeFetch });

        var results = await geocoder.geocode('10 Main St, Springfield, ZZ 00001');

        seen.length.should.equal(1);
        seen[0].url.should.equal('https://geocoder.mollusk.io/v1/geocode');
        seen[0].init.method.should.equal('POST');
        seen[0].init.headers.authorization.should.equal('Bearer mgk_test_key');
        seen[0].init.headers['content-type'].should.equal('application/json');
        results[0].provider.should.equal('mollusk');
        results[0].latitude.should.equal(30.000203);
      });
    });

    describe('#reverse', () => {
      test('Should post the point', done => {
        var answer = Object.assign({}, OK_ANSWER, { accuracy: 'nearest_address', distance_m: 3.2 });
        var adapter = adapterAnswering(200, { request_id: 'r', result: answer, attribution: ATTRIBUTION });
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });

        geocoder.reverse({ lat: 30.00018, lon: -139.99896 }, function (err, results) {
          expect(err).to.equal(false);
          adapter.calls[0].url.should.equal('https://geocoder.mollusk.io/v1/reverse');
          JSON.parse(adapter.calls[0].options.body).should.deep.equal({ lat: 30.00018, lon: -139.99896 });
          results[0].extra.distance.should.equal(3.2);
          results[0].extra.accuracy.should.equal('nearest_address');
          done();
        });
      });

      test('Should ask for inside_parcel when set', done => {
        var adapter = adapterAnswering(200, { request_id: 'r', result: OK_ANSWER, attribution: ATTRIBUTION });
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key', insideParcel: true });

        geocoder.reverse({ lat: '30.00018', lon: '-139.99896' }, function (err) {
          expect(err).to.equal(false);
          JSON.parse(adapter.calls[0].options.body).should.deep.equal({ lat: 30.00018, lon: -139.99896, inside_parcel: true });
          done();
        });
      });
    });

    describe('#batchGeocode', () => {
      test('Should post one bulk call and keep the input order', done => {
        var adapter = {
          supportsHttps: function () { return true; },
          calls: [],
          post: function (url, params, options, callback) {
            this.calls.push({ url: url, options: options });
            var sent = JSON.parse(options.body).addresses;
            var results = sent.map(function (item, index) {
              if (index === 1) {
                return { index: index, id: item.id, error: { code: 'bad_request', message: 'Send either address or street.' } };
              }
              if (index === 2) {
                return { index: index, id: item.id, code: 'NO_MATCH', confidence: 0 };
              }
              return Object.assign({ index: index, id: item.id }, OK_ANSWER);
            });
            callback(false, response(200, { request_id: 'r', results: results.reverse(), attribution: ATTRIBUTION }));
          }
        };
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });

        geocoder.batchGeocode(['10 Main St, Springfield, ZZ 00001', { city: '' }, '1 Nowhere Rd'], function (err, data) {
          expect(err).to.equal(null);
          adapter.calls.length.should.equal(1);
          adapter.calls[0].url.should.equal('https://geocoder.mollusk.io/v1/geocode/bulk');
          JSON.parse(adapter.calls[0].options.body).addresses.should.deep.equal([
            { id: 0, address: '10 Main St, Springfield, ZZ 00001' },
            { id: 1 },
            { id: 2, address: '1 Nowhere Rd' }
          ]);
          data.length.should.equal(3);
          expect(data[0].error).to.equal(null);
          data[0].value[0].latitude.should.equal(30.000203);
          data[1].error.errorCode.should.equal('bad_request');
          data[1].value.should.deep.equal([]);
          expect(data[2].error).to.equal(null);
          data[2].value.length.should.equal(0);
          done();
        });
      });

      test('Should split more than 1,000 addresses into several calls', done => {
        var adapter = {
          supportsHttps: function () { return true; },
          sizes: [],
          post: function (url, params, options, callback) {
            var sent = JSON.parse(options.body).addresses;
            this.sizes.push(sent.length);
            callback(false, response(200, {
              request_id: 'r',
              results: sent.map(function (item, index) { return Object.assign({ index: index, id: item.id }, OK_ANSWER); }),
              attribution: ATTRIBUTION
            }));
          }
        };
        var geocoder = new MolluskGeocoder(adapter, { apiKey: 'mgk_test_key' });
        var addresses = [];
        for (var i = 0; i < 2001; i++) {
          addresses.push(i + ' Main St, Springfield, ZZ');
        }
        geocoder.batchGeocode(addresses, function (err, data) {
          expect(err).to.equal(null);
          adapter.sizes.should.deep.equal([1000, 1000, 1]);
          data.length.should.equal(2001);
          done();
        });
      });

      test('Should call back the error of a refused call', done => {
        var geocoder = new MolluskGeocoder(
          adapterAnswering(402, { error: { code: 'quota_exceeded', message: 'No records left.', request_id: 'r' } }),
          { apiKey: 'mgk_test_key' }
        );
        geocoder.batchGeocode(['10 Main St'], function (err) {
          err.code.should.equal(402);
          err.errorCode.should.equal('quota_exceeded');
          done();
        });
      });
    });
  });
})();
