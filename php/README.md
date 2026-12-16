# Mollusk Geocoder provider for Geocoder PHP (draft, not published)

A [Geocoder PHP](https://github.com/geocoder-php/Geocoder) provider for Mollusk Geocoder (US addresses), as a
standalone Composer package: `mollusk-inc/geocoder-php-provider`, namespace `Mollusk\Geocoder`. It works with any
PSR-18 HTTP client. **Not on Packagist** and no pull request to geocoder-php has been opened.

```php
use Geocoder\Query\GeocodeQuery;
use Geocoder\Query\ReverseQuery;
use Geocoder\StatefulGeocoder;
use Mollusk\Geocoder\Mollusk;

$client = new \Symfony\Component\HttpClient\Psr18Client();      // or Guzzle 7, or any PSR-18 client
$provider = new Mollusk($client, getenv('MOLLUSK_API_KEY'));     // mgk_live_... or mgk_test_...
$geocoder = new StatefulGeocoder($provider, 'en');

$result = $geocoder->geocodeQuery(GeocodeQuery::create('10 Main St, Springfield, ZZ 00001'));
$address = $result->first();                                     // Mollusk\Geocoder\Model\MolluskAddress
$address->getCoordinates(); $address->getAccuracy(); $address->getAttribution();

$provider->geocodeQuery(GeocodeQuery::create('')->withData('street', '10 Main St')->withData('state', 'ZZ'));
$provider->reverseQuery(ReverseQuery::fromCoordinates(30.00018, -139.99896)->withData('inside_parcel', true));

$results = $provider->geocodeBatch(['a' => '10 Main St, Springfield, ZZ 00001', 'b' => '1 Nowhere Rd'], $errors);
```

- `geocodeQuery` posts to `/v1/geocode`: the query text as `address`, or the parts given as query data (`street`,
  `unit`, `city`, `county`, `state`, `zip`, `candidate_id`).
- `reverseQuery` posts to `/v1/reverse`; `inside_parcel` as query data.
- `geocodeBatch` (beyond the Provider interface) posts to `/v1/geocode/bulk`, 1,000 queries a call, and returns one
  collection per query with the same keys; item errors go in `$errors`.
- OK and APPROXIMATE answers give one `MolluskAddress` (with `getCode`, `getAccuracy`, `getConfidence`,
  `getFormattedAddress`, `getCountyFips`, `getParcelId`, `getMolluskParcelId`, `getDistance`, `getNotes`,
  `getAttribution`, `getDataVersion`); NO_MATCH, AMBIGUOUS, UNSUPPORTED and BAD_ADDRESS give an empty collection.
- The key is sent as `Authorization: Bearer ...`. HTTP errors map to Geocoder exceptions: 401/403
  `InvalidCredentials`, 402/429 `QuotaExceeded` (the message has the error code and Retry-After), 400/413
  `InvalidArgument`, others `InvalidServerResponse`. The provider does not retry.
- Show `getAttribution()` wherever you show or pass on results.

## Test

```bash
composer install && vendor/bin/phpunit
# without PHP: docker run --rm -v "$PWD":/app -w /app composer:2.8 sh -c 'composer install -q && vendor/bin/phpunit'
```

18 PHPUnit tests with `php-http/mock-client` (no network): request shape, headers, result mapping, empty answers,
errors, batch order and splitting. Run here on PHP 8.4 with the newest dependencies (`willdurand/geocoder` 5.0,
`common-http` 4.7) and the lowest allowed ones (4.4 / 4.6). Not tested: live calls, PHP 8.0.

## Notes for the owner

- **Publishing**: Packagist needs a public repository; this folder would become its own repo (e.g.
  `molluskinc/geocoder-php-provider`) with this folder as its root, then be submitted on packagist.org from the
  owner's account. Nothing is published.
- **Upstream**: geocoder-php keeps its providers in its monorepo (`src/Provider/<Name>`, namespace
  `Geocoder\Provider\<Name>`, package `geocoder-php/<name>-provider`, cached-response integration tests from
  `geocoder-php/provider-integration-tests`). Third-party providers are welcome as separate packages and are
  listed in their README; moving this into the monorepo would mean renaming the namespace to
  `Geocoder\Provider\Mollusk` and adding the integration test with recorded responses (needs a key). A separate
  package keeps our namespace and release cadence; suggested route: publish the package, then open a small PR
  that adds it to the "third-party providers" list in their README.
- License MIT (as geocoder-php).
