<?php

declare(strict_types=1);

/*
 * @license MIT License. Copyright (c) 2026 Mollusk, Inc.
 */

namespace Mollusk\Geocoder\Tests;

use Geocoder\Exception\InvalidArgument;
use Geocoder\Exception\InvalidCredentials;
use Geocoder\Exception\InvalidServerResponse;
use Geocoder\Exception\QuotaExceeded;
use Geocoder\Exception\UnsupportedOperation;
use Geocoder\Query\GeocodeQuery;
use Geocoder\Query\ReverseQuery;
use Geocoder\StatefulGeocoder;
use Http\Mock\Client as MockClient;
use Mollusk\Geocoder\Model\MolluskAddress;
use Mollusk\Geocoder\Mollusk;
use Nyholm\Psr7\Response;
use PHPUnit\Framework\TestCase;
use Psr\Http\Message\RequestInterface;

final class MolluskTest extends TestCase
{
    private const ATTRIBUTION = ['Public parcel, building footprint and address data'];

    /** A test key answers from sample data in an invented state ZZ. */
    private const OK = [
        'code' => 'OK',
        'accuracy' => 'rooftop',
        'lat' => 30.000203,
        'lon' => -139.998951,
        'confidence' => 0.95,
        'county_fips' => '99001',
        'parcel_id' => '99001.12-0034',
        'mollusk_parcel_id' => 'mp_01jb2x',
        'address' => [
            'house_number' => '10',
            'street' => 'Main St',
            'city' => 'Springfield',
            'state' => 'ZZ',
            'zip' => '00001',
            'formatted' => '10 Main St, Springfield, ZZ 00001',
        ],
        'corrections' => [],
        'notes' => ['zip_corrected'],
    ];

    private static function json(int $status, array|string $body, array $headers = []): Response
    {
        return new Response($status, ['Content-Type' => 'application/json'] + $headers, is_string($body) ? $body : json_encode($body));
    }

    private static function single(array $answer): Response
    {
        return self::json(200, ['request_id' => 'r', 'result' => $answer, 'data_version' => '2026m12d', 'code_version' => '0.1.0', 'attribution' => self::ATTRIBUTION]);
    }

    /** @return array<string, mixed> */
    private static function body(RequestInterface $request): array
    {
        return json_decode((string) $request->getBody(), true);
    }

    public function testNeedsAKey(): void
    {
        $this->expectException(InvalidCredentials::class);
        new Mollusk(new MockClient(), ' ');
    }

    public function testName(): void
    {
        $this->assertSame('mollusk', (new Mollusk(new MockClient(), 'mgk_test_key'))->getName());
    }

    public function testGeocodePostsJsonWithTheKeyInTheHeader(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(self::OK));
        $provider = new Mollusk($client, 'mgk_test_key');

        $result = $provider->geocodeQuery(GeocodeQuery::create('10 Main St, Springfield, ZZ 00001'));

        $request = $client->getLastRequest();
        $this->assertSame('POST', $request->getMethod());
        $this->assertSame('https://geocoder.mollusk.io/v1/geocode', (string) $request->getUri());
        $this->assertStringNotContainsString('mgk_', (string) $request->getUri());
        $this->assertSame('Bearer mgk_test_key', $request->getHeaderLine('Authorization'));
        $this->assertSame('application/json', $request->getHeaderLine('Content-Type'));
        $this->assertSame(['address' => '10 Main St, Springfield, ZZ 00001'], self::body($request));

        $this->assertCount(1, $result);
        /** @var MolluskAddress $address */
        $address = $result->first();
        $this->assertInstanceOf(MolluskAddress::class, $address);
        $this->assertSame('mollusk', $address->getProvidedBy());
        $this->assertEqualsWithDelta(30.000203, $address->getCoordinates()->getLatitude(), 1e-9);
        $this->assertEqualsWithDelta(-139.998951, $address->getCoordinates()->getLongitude(), 1e-9);
        $this->assertSame('10', $address->getStreetNumber());
        $this->assertSame('Main St', $address->getStreetName());
        $this->assertSame('Springfield', $address->getLocality());
        $this->assertSame('00001', $address->getPostalCode());
        $this->assertSame('ZZ', $address->getAdminLevels()->get(1)->getCode());
        $this->assertSame('US', $address->getCountry()->getCode());
        $this->assertSame('OK', $address->getCode());
        $this->assertSame('rooftop', $address->getAccuracy());
        $this->assertSame(0.95, $address->getConfidence());
        $this->assertSame('10 Main St, Springfield, ZZ 00001', $address->getFormattedAddress());
        $this->assertSame('99001', $address->getCountyFips());
        $this->assertSame('99001.12-0034', $address->getParcelId());
        $this->assertSame('mp_01jb2x', $address->getMolluskParcelId());
        $this->assertSame(['zip_corrected'], $address->getNotes());
        $this->assertSame(self::ATTRIBUTION, $address->getAttribution());
        $this->assertSame('2026m12d', $address->getDataVersion());
    }

    public function testAddressPartsFromQueryData(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(self::OK));
        $provider = new Mollusk($client, 'mgk_test_key', 'https://staging.example.test/');

        $provider->geocodeQuery(GeocodeQuery::create('ignored when street is set')
            ->withData('street', '10 Main St')->withData('unit', 'Apt 4')
            ->withData('county', 'Alpha')->withData('state', 'ZZ')->withData('zip', ''));

        $request = $client->getLastRequest();
        $this->assertSame('https://staging.example.test/v1/geocode', (string) $request->getUri());
        $this->assertSame(['street' => '10 Main St', 'unit' => 'Apt 4', 'county' => 'Alpha', 'state' => 'ZZ'], self::body($request));
    }

    public function testNoMatchGivesAnEmptyCollection(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(['code' => 'NO_MATCH', 'confidence' => 0, 'notes' => ['unknown_city']]));
        $result = (new Mollusk($client, 'mgk_test_key'))->geocodeQuery(GeocodeQuery::create('1 Nowhere Rd, Springfield, ZZ'));
        $this->assertCount(0, $result);
    }

    public function testAmbiguousGivesAnEmptyCollection(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(['code' => 'AMBIGUOUS', 'confidence' => 0, 'candidates' => [['candidate_id' => 'c1.ZZ.99001.main_20st.10.00001']]]));
        $this->assertCount(0, (new Mollusk($client, 'mgk_test_key'))->geocodeQuery(GeocodeQuery::create('10 Main St, ZZ')));
    }

    public function testIpAddressesAreNotSupported(): void
    {
        $this->expectException(UnsupportedOperation::class);
        (new Mollusk(new MockClient(), 'mgk_test_key'))->geocodeQuery(GeocodeQuery::create('127.0.0.1'));
    }

    public function testReverse(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(['accuracy' => 'inside_parcel', 'distance_m' => 0.0] + self::OK));
        $provider = new Mollusk($client, 'mgk_test_key');

        $result = $provider->reverseQuery(ReverseQuery::fromCoordinates(30.00018, -139.99896)->withData('inside_parcel', true));

        $request = $client->getLastRequest();
        $this->assertSame('https://geocoder.mollusk.io/v1/reverse', (string) $request->getUri());
        $this->assertSame(['lat' => 30.00018, 'lon' => -139.99896, 'inside_parcel' => true], self::body($request));
        $this->assertSame('inside_parcel', $result->first()->getAccuracy());
        $this->assertSame(0.0, $result->first()->getDistance());
    }

    public function testWorksThroughStatefulGeocoder(): void
    {
        $client = new MockClient();
        $client->addResponse(self::single(self::OK));
        $geocoder = new StatefulGeocoder(new Mollusk($client, 'mgk_test_key'), 'en');
        $this->assertCount(1, $geocoder->geocode('10 Main St, Springfield, ZZ 00001'));
    }

    /**
     * @dataProvider errors
     *
     * @param class-string<\Throwable> $exception
     */
    public function testErrors(int $status, array|string $body, array $headers, string $exception, string $message): void
    {
        $client = new MockClient();
        $client->addResponse(self::json($status, $body, $headers));
        $this->expectException($exception);
        $this->expectExceptionMessage($message);
        (new Mollusk($client, 'mgk_test_key'))->geocodeQuery(GeocodeQuery::create('10 Main St'));
    }

    public static function errors(): array
    {
        $e = fn (string $code, string $message) => ['error' => ['code' => $code, 'message' => $message, 'request_id' => 'r']];

        return [
            'invalid key' => [401, $e('invalid_key', 'Send a valid API key.'), [], InvalidCredentials::class, 'invalid_key: Send a valid API key.'],
            'revoked key' => [403, $e('key_revoked', 'This key was revoked.'), [], InvalidCredentials::class, 'key_revoked'],
            'quota' => [402, $e('quota_exceeded', 'No records left.'), [], QuotaExceeded::class, 'quota_exceeded'],
            'rate' => [429, $e('rate_limited', 'Over the rate.'), ['Retry-After' => '2'], QuotaExceeded::class, 'rate_limited: Over the rate. (retry after 2 s)'],
            'bad request' => [400, $e('bad_request', 'Send either address or street.'), [], InvalidArgument::class, 'bad_request'],
            'internal' => [500, $e('internal', 'Our fault.'), [], InvalidServerResponse::class, 'internal: Our fault.'],
            'load balancer' => [502, '<html>Bad Gateway</html>', [], InvalidServerResponse::class, 'HTTP 502'],
        ];
    }

    public function testBatchKeepsOrderKeysAndItemErrors(): void
    {
        $client = new MockClient();
        $client->addResponse(self::json(200, [
            'request_id' => 'r',
            'results' => [
                ['index' => 2, 'id' => 2, 'code' => 'NO_MATCH', 'confidence' => 0],
                ['index' => 1, 'id' => 1, 'error' => ['code' => 'bad_request', 'message' => 'Send either address or street.']],
                ['index' => 0, 'id' => 0] + self::OK,
            ],
            'data_version' => 'd',
            'code_version' => 'c',
            'attribution' => self::ATTRIBUTION,
        ]));
        $provider = new Mollusk($client, 'mgk_test_key');

        $out = $provider->geocodeBatch([
            'home' => '10 Main St, Springfield, ZZ 00001',
            'empty' => GeocodeQuery::create(' '),
            'nowhere' => '1 Nowhere Rd',
        ], $errors);

        $request = $client->getLastRequest();
        $this->assertSame('https://geocoder.mollusk.io/v1/geocode/bulk', (string) $request->getUri());
        $this->assertSame(['addresses' => [
            ['id' => 0, 'address' => '10 Main St, Springfield, ZZ 00001'],
            ['id' => 1],
            ['id' => 2, 'address' => '1 Nowhere Rd'],
        ]], self::body($request));
        $this->assertSame(['home', 'empty', 'nowhere'], array_keys($out));
        $this->assertCount(1, $out['home']);
        $this->assertCount(0, $out['empty']);
        $this->assertCount(0, $out['nowhere']);
        $this->assertSame(['empty' => ['code' => 'bad_request', 'message' => 'Send either address or street.']], $errors);
    }

    public function testBatchSplitsAt1000(): void
    {
        $client = new MockClient();
        $sizes = [];
        $client->setDefaultResponse(self::json(200, ['request_id' => 'r', 'results' => [], 'attribution' => self::ATTRIBUTION]));
        $provider = new Mollusk($client, 'mgk_test_key');
        $queries = [];
        for ($i = 0; $i < 2001; ++$i) {
            $queries[] = $i.' Main St, Springfield, ZZ';
        }

        $out = $provider->geocodeBatch($queries, $errors);

        foreach ($client->getRequests() as $request) {
            $sizes[] = count(self::body($request)['addresses']);
        }
        $this->assertSame([1000, 1000, 1], $sizes);
        $this->assertCount(2001, $out);
        $this->assertSame('not_answered', $errors[2000]['code']);
    }
}
