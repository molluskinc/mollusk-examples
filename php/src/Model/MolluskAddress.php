<?php

declare(strict_types=1);

/*
 * @license MIT License. Copyright (c) 2026 Mollusk, Inc.
 */

namespace Mollusk\Geocoder\Model;

use Geocoder\Model\Address;

/**
 * An address answered by Mollusk Geocoder, with the answer's extra fields.
 */
final class MolluskAddress extends Address
{
    /** The match code: OK or APPROXIMATE (answers without a point give no address). */
    private ?string $code = null;

    /** What the point is: rooftop, address_point, parcel, range, street, zip, city; reverse: inside_parcel, nearest_address, nearest_street. */
    private ?string $accuracy = null;

    /** How sure the match is, 0 to 1 (a rank, not a probability). */
    private ?float $confidence = null;

    /** The address on one line, as the data holds it. */
    private ?string $formattedAddress = null;

    /** The unit, as the caller gave it. */
    private ?string $unit = null;

    /** The 5-digit county FIPS code of the point. */
    private ?string $countyFips = null;

    /** The parcel that holds the point, when known. */
    private ?string $parcelId = null;

    /** The same parcel in Mollusk's other parcel data. */
    private ?string $molluskParcelId = null;

    /** Reverse only: metres from the given point. */
    private ?float $distance = null;

    /** The data that answered, such as 2026m12d. */
    private ?string $dataVersion = null;

    /** @var list<string> Stable codes of what is unusual about the answer. */
    private array $notes = [];

    /** @var list<string> Licence notices to show where results are shown or passed on. */
    private array $attribution = [];

    public function withCode(?string $code): self
    {
        $new = clone $this;
        $new->code = $code;

        return $new;
    }

    public function getCode(): ?string
    {
        return $this->code;
    }

    public function withAccuracy(?string $accuracy): self
    {
        $new = clone $this;
        $new->accuracy = $accuracy;

        return $new;
    }

    public function getAccuracy(): ?string
    {
        return $this->accuracy;
    }

    public function withConfidence(?float $confidence): self
    {
        $new = clone $this;
        $new->confidence = $confidence;

        return $new;
    }

    public function getConfidence(): ?float
    {
        return $this->confidence;
    }

    public function withFormattedAddress(?string $formattedAddress): self
    {
        $new = clone $this;
        $new->formattedAddress = $formattedAddress;

        return $new;
    }

    public function getFormattedAddress(): ?string
    {
        return $this->formattedAddress;
    }

    public function withUnit(?string $unit): self
    {
        $new = clone $this;
        $new->unit = $unit;

        return $new;
    }

    public function getUnit(): ?string
    {
        return $this->unit;
    }

    public function withCountyFips(?string $countyFips): self
    {
        $new = clone $this;
        $new->countyFips = $countyFips;

        return $new;
    }

    public function getCountyFips(): ?string
    {
        return $this->countyFips;
    }

    public function withParcelId(?string $parcelId): self
    {
        $new = clone $this;
        $new->parcelId = $parcelId;

        return $new;
    }

    public function getParcelId(): ?string
    {
        return $this->parcelId;
    }

    public function withMolluskParcelId(?string $molluskParcelId): self
    {
        $new = clone $this;
        $new->molluskParcelId = $molluskParcelId;

        return $new;
    }

    public function getMolluskParcelId(): ?string
    {
        return $this->molluskParcelId;
    }

    public function withDistance(?float $distance): self
    {
        $new = clone $this;
        $new->distance = $distance;

        return $new;
    }

    public function getDistance(): ?float
    {
        return $this->distance;
    }

    public function withDataVersion(?string $dataVersion): self
    {
        $new = clone $this;
        $new->dataVersion = $dataVersion;

        return $new;
    }

    public function getDataVersion(): ?string
    {
        return $this->dataVersion;
    }

    /**
     * @param list<string> $notes
     */
    public function withNotes(array $notes): self
    {
        $new = clone $this;
        $new->notes = $notes;

        return $new;
    }

    /**
     * @return list<string>
     */
    public function getNotes(): array
    {
        return $this->notes;
    }

    /**
     * @param list<string> $attribution
     */
    public function withAttribution(array $attribution): self
    {
        $new = clone $this;
        $new->attribution = $attribution;

        return $new;
    }

    /**
     * @return list<string>
     */
    public function getAttribution(): array
    {
        return $this->attribution;
    }
}
