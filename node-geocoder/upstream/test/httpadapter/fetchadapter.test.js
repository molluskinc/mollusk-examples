const chai = require('chai');
chai.should();

const FetchAdapter = require('../../lib/httpadapter/fetchadapter.js');

describe('FetchAdapter', () => {
  describe('#post', () => {
    test('custom headers are added to the request headers, not put in their place', async () => {
      let seen;
      const adapter = new FetchAdapter({
        headers: { 'x-custom': '1', 'user-agent': 'my-app' },
        fetch: (url, init) => {
          seen = init;
          return Promise.resolve({ status: 200 });
        }
      });

      await adapter.post('https://example.com/x', {}, { headers: { authorization: 'Bearer k', 'content-type': 'application/json' }, body: '{}' });

      seen.headers.should.deep.equal({
        authorization: 'Bearer k',
        'content-type': 'application/json',
        'user-agent': 'my-app',
        'x-custom': '1'
      });
    });
  });
});
