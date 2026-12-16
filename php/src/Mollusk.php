<?php

declare(strict_types=1);

/*
 * Mollusk Geocoder provider for Geocoder PHP.
 *
 * @license MIT License. Copyright (c) 2026 Mollusk, Inc.
 */

namespace Mollusk\Geocoder;

use Geocoder\Collection;
use Geocoder\Exception\InvalidArgument;
use Geocoder\Exception\InvalidCredentials;
use Geocoder\Exception\InvalidServerResponse;
use Geocoder\Exception\QuotaExceeded;
use Geocoder\Exception\UnsupportedOperation;
use Geocoder\Http\Provider\AbstractHttpProvider;
use Geocoder\Model\AddressBuilder;
use Geocoder\Model\AddressCollection;
use Geocoder\Provider\Provider;
use Geocoder\Query\GeocodeQuery;
use Geocoder\Query\ReverseQuery;
use Mollusk\Geocoder\Model\MolluskAddress;
use Psr\Http\Client\ClientInterface;

/**
 * Mollusk Geocoder: forward and reverse geocoding of US addresses.
 *
 * Works with any PSR-18 HTTP client. The API key is sent in the Authorization
 * header, never in the URL.
 *
 * Query data (GeocodeQuery::withData) understood by geocodeQuery():
 *   street, unit, city, county, state, zip - address parts; with street the
 *                                            query text is not sent
 *   candidate_id                           - an AMBIGUOUS answer's candidate
 * and by reverseQuery(): inside_parcel (bool).
 *
 * @see https://geocoder.mollusk.io/docs
 */
final class Mollusk extends AbstractHttpProvider implements Provider
{
    public const DEFAULT_BASE_URL = 'https://geocoder.mollusk.io';

    /** Items in one bulk call. */
    public const MAX_BULK_ITEMS = 1000;

    private const PART_FIELDS = ['street', 'unit', 'city', 'county', 'state', 'zip', 'candidate_id'];

    private string $apiKey;

    private string $baseUrl;

    /**
     * @param ClientInterface $client  a PSR-18 HTTP client
     * @param string          $apiKey  a Mollusk API key (mgk_live_... or mgk_test_...)
     * @param string|null     $baseUrl another API base URL (tests, a staging copy)
     */
    public function __construct(ClientInterface $client, string $apiKey, ?string $baseUrl = null)
    {
        if ('' === trim($apiKey)) {
            throw new InvalidCredentials('No API key provided.');
        }
        $this->apiKey = trim($apiKey);
        $this->baseUrl = rtrim($baseUrl ?? self::DEFAULT_BASE_URL, '/');
        parent::__construct($client);
    }

    public function getName(): string
    {
        return 'mollusk';
    }

    public function geocodeQuery(GeocodeQuery $query): Collection
    {
        $text = $query->getText();
        if (false !== filter_var($text, FILTER_VALIDATE_IP)) {
            throw new UnsupportedOperation('The Mollusk provider does not support IP addresses, only street addresses.');
        }

        $json = $this->post('/v1/geocode', $this->geocodeBody($query));

        return $this->collection($json['result'] ?? null, $json);
    }

    public function reverseQuery(ReverseQuery $query): Collection
    {
        $coordinates = $query->getCoordinates();
        $body = ['lat' => $coordinates->getLatitude(), 'lon' => $coordinates->getLongitude()];
        if (true === $query->getData('inside_parcel')) {
            $body['inside_parcel'] = true;
        }

        $json = $this->post('/v1/reverse', $body);

        return $this->collection($json['result'] ?? null, $json);
    }

    /**
     * Geocodes many queries with the bulk endpoint (1,000 a call). Returns one
     * collection for each query, in the same order and with the same keys. A
     * query the API refused alone (bad_request) or did not answer in time
     * (not_answered, internal) gives an empty collection; see the item's error
     * in $errors[key] (code and message).
     *
     * Each answered query is one record of the plan. The bulk call spends one
     * of the key's calls a second for each item: a call of n items is followed
     * by a wait (429) when n is over two seconds of the key's rate.
     *
     * @param array<array-key, GeocodeQuery|string>                   $queries
     * @param array<array-key, array{code: string, message: string}>|null $errors filled with the item errors
     *
     * @return array<array-key, Collection>
     */
    public function geocodeBatch(array $queries, ?array &$errors = null): array
    {
        $errors = [];
        $out = [];
        $keys = array_keys($queries);
        foreach (array_chunk($keys, self::MAX_BULK_ITEMS) as $chunk) {
            $items = [];
            foreach ($chunk as $i => $key) {
                $q = $queries[$key];
                $q = $q instanceof GeocodeQuery ? $q : GeocodeQuery::create((string) $q);
                $items[] = ['id' => $i] + $this->geocodeBody($q);
            }
            $json = $this->post('/v1/geocode/bulk', ['addresses' => $items]);
            $byIndex = [];
            foreach ($json['results'] ?? [] as $item) {
                $byIndex[(int) $item['index']] = $item;
            }
            foreach ($chunk as $i => $key) {
                $item = $byIndex[$i] ?? null;
                if (null === $item) {
                    $errors[$key] = ['code' => 'not_answered', 'message' => 'No result came back for this item.'];
                    $out[$key] = new AddressCollection([]);
                } elseif (isset($item['error'])) {
                    $errors[$key] = ['code' => (string) $item['error']['code'], 'message' => (string) $item['error']['message']];
                    $out[$key] = new AddressCollection([]);
                } else {
                    $out[$key] = $this->collection($item, $json);
                }
            }
        }

        return $out;
    }

    /**
     * @return array<string, string>
     */
    private function geocodeBody(GeocodeQuery $query): array
    {
        $body = [];
        foreach (self::PART_FIELDS as $field) {
            $value = $query->getData($field);
            if (null !== $value && '' !== $value) {
                $body[$field] = (string) $value;
            }
        }
        if (!isset($body['street']) && '' !== trim($query->getText())) {
            $body['address'] = $query->getText();
        }

        return $body;
    }

    /**
     * POSTs a JSON body and decodes the answer.
     *
     * @param array<string, mixed> $body
     *
     * @return array<string, mixed>
     */
    private function post(string $path, array $body): array
    {
        $url = $this->baseUrl.$path;
        $request = $this->createRequest('POST', $url, [
            'Authorization' => 'Bearer '.$this->apiKey,
            'Content-Type' => 'application/json',
            'Accept' => 'application/json',
        ], json_encode($body, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));

        $response = $this->getHttpClient()->sendRequest($request);
        $status = $response->getStatusCode();
        $content = (string) $response->getBody();
        $json = json_decode($content, true);

        if (200 === $status) {
            if (!is_array($json)) {
                throw InvalidServerResponse::create($url, $status);
            }

            return $json;
        }

        // 502 and 504 come from the load balancer and may not be JSON.
        $code = is_array($json) && isset($json['error']['code']) ? (string) $json['error']['code'] : '';
        $message = is_array($json) && isset($json['error']['message']) ? (string) $json['error']['message'] : 'HTTP '.$status;
        $text = sprintf('Mollusk Geocoder: %s%s', '' !== $code ? $code.': ' : '', $message);
        $retryAfter = $response->getHeaderLine('Retry-After');
        if ('' !== $retryAfter) {
            $text .= sprintf(' (retry after %s s)', $retryAfter);
        }

        switch (true) {
            case 401 === $status:
            case 403 === $status:
                throw new InvalidCredentials($text);
            case 402 === $status:
            case 429 === $status:
                throw new QuotaExceeded($text);
            case 400 === $status:
            case 413 === $status:
                throw new InvalidArgument($text);
            default:
                throw new InvalidServerResponse($text, $status);
        }
    }

    /**
     * One address for an answer with a point (OK, APPROXIMATE); none for NO_MATCH,
     * AMBIGUOUS, UNSUPPORTED and BAD_ADDRESS.
     *
     * @param array<string, mixed>|null $answer
     * @param array<string, mixed>      $json
     */
    private function collection(?array $answer, array $json): AddressCollection
    {
        if (null === $answer || !in_array($answer['code'] ?? null, ['OK', 'APPROXIMATE'], true)
            || !isset($answer['lat'], $answer['lon'])) {
            return new AddressCollection([]);
        }

        $parts = is_array($answer['address'] ?? null) ? $answer['address'] : [];
        $builder = new AddressBuilder($this->getName());
        $builder->setCoordinates((float) $answer['lat'], (float) $answer['lon']);
        $builder->setStreetNumber($parts['house_number'] ?? null);
        $builder->setStreetName($parts['street'] ?? null);
        $builder->setLocality($parts['city'] ?? null);
        $builder->setPostalCode($parts['zip'] ?? null);
        if (isset($parts['state'])) {
            $builder->addAdminLevel(1, (string) $parts['state'], (string) $parts['state']);
        }
        $builder->setCountry('United States');
        $builder->setCountryCode('US');

        /** @var MolluskAddress $address */
        $address = $builder->build(MolluskAddress::class);
        $address = $address
            ->withCode((string) $answer['code'])
            ->withAccuracy(isset($answer['accuracy']) ? (string) $answer['accuracy'] : null)
            ->withConfidence(isset($answer['confidence']) ? (float) $answer['confidence'] : null)
            ->withFormattedAddress(isset($parts['formatted']) ? (string) $parts['formatted'] : null)
            ->withUnit(isset($parts['unit']) ? (string) $parts['unit'] : null)
            ->withCountyFips(isset($answer['county_fips']) ? (string) $answer['county_fips'] : null)
            ->withParcelId(isset($answer['parcel_id']) ? (string) $answer['parcel_id'] : null)
            ->withMolluskParcelId(isset($answer['mollusk_parcel_id']) ? (string) $answer['mollusk_parcel_id'] : null)
            ->withDistance(isset($answer['distance_m']) ? (float) $answer['distance_m'] : null)
            ->withNotes(array_map('strval', $answer['notes'] ?? []))
            ->withAttribution(array_map('strval', $json['attribution'] ?? []))
            ->withDataVersion(isset($json['data_version']) ? (string) $json['data_version'] : null);

        return new AddressCollection([$address]);
    }
}
