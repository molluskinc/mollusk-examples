# Draft: listing in geocoder-php's README (after the package is on Packagist)

geocoder-php lists third-party provider packages in its README's provider table, marked "(third-party
package*)". Once `mollusk-inc/geocoder-php-provider` is public on Packagist, a one-line PR could add (in the
"Address" table, as a worldwide/US row, in their format):

```
| [Mollusk](https://github.com/molluskinc/geocoder-php-provider) (third-party package*) | `mollusk-inc/geocoder-php-provider` | address, reverse <br> [Website](https://geocoder.mollusk.io/docs) | [![Latest Stable Version](https://poser.pugx.org/mollusk-inc/geocoder-php-provider/v/stable)](https://packagist.org/packages/mollusk-inc/geocoder-php-provider) <br>[![Total Downloads](https://poser.pugx.org/mollusk-inc/geocoder-php-provider/downloads)](https://packagist.org/packages/mollusk-inc/geocoder-php-provider) |
```

**PR title:** Add Mollusk (third-party provider) to the README

**PR body:** Adds a row for `mollusk-inc/geocoder-php-provider`, a third-party provider for Mollusk Geocoder
(US addresses: geocode, reverse, and a bulk helper). It follows the provider conventions (AbstractHttpProvider,
PSR-18 client, Geocoder exceptions) and has its own tests. I work on Mollusk Geocoder.

Not opened. The repository URL above is a placeholder until the owner creates the public repository.
