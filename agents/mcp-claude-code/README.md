# Claude Code + the Mollusk MCP server

Connect [Claude Code](https://code.claude.com/docs/en/mcp) to the Mollusk MCP server and it can geocode, reverse
geocode, geocode up to 1,000 addresses at once and look up the parcel behind an address while it works on your
files. No code and no API key: the server signs you in with your Mollusk account.

## Connect

One command, for every project (`--scope user`) or only the current one (leave the flag out):

```sh
claude mcp add --transport http mollusk https://mcp.mollusk.io/mcp --scope user
```

Or share it with your team through the project's `.mcp.json` (commit it; it holds no secret):

```json
{
  "mcpServers": {
    "mollusk": {
      "type": "http",
      "url": "https://mcp.mollusk.io/mcp"
    }
  }
}
```

Then start `claude`, type `/mcp`, choose **mollusk** and **Authenticate**. Your browser opens the Mollusk sign-in
page; sign in, check the app shown, choose Allow. A free Mollusk account is enough to start.

- The server speaks MCP over Streamable HTTP. There is no SSE endpoint and no local package.
- Do not add an `Authorization` header or an API key: the server accepts only the sign-in.
- The MCP server's credits are its own, listed at [mcp.mollusk.io](https://mcp.mollusk.io/).

### Tools

In Claude Code the tools are named `mcp__mollusk__<tool>`:

| Tool | Does |
|:--|:--|
| `geocode` | one US address to a point, with match code, accuracy and parcel |
| `geocode_batch` | up to 1,000 addresses in one call, answers in the same order |
| `reverse_geocode` | a latitude/longitude to the nearest address and the parcel it falls in |
| `resolve_address` | an address to its Mollusk parcel ID(s), state and county |
| `get_property_context` | a parcel's recorded facts and permit history |

`/mcp` lists the full, current set (the server also has area, coverage and usage tools).

## Three workflows

The sample files are in [`samples/`](samples). Copy them into a project, or point the prompts at your own files.
Each prompt works as typed in an interactive session.

### 1. Clean a CSV of addresses

[`samples/addresses.csv`](samples/addresses.csv) has five addresses: well-formed, lower-case with no ZIP, and one
with no city at all.

> Read samples/addresses.csv. Geocode the `address` column with the mollusk geocode_batch tool (all rows in one
> call). Write samples/addresses_clean.csv with the original columns plus `formatted_address`, `lat`, `lon`,
> `code`, `accuracy` and `notes`. Then write samples/review.csv with only the rows that need a person: code
> AMBIGUOUS (list the candidate addresses), NO_MATCH, or an accuracy of `zip` or `city`. Summarize the counts by code.

What to expect: OK rows get a standardized address and a rooftop or address-point location; the address with no
ZIP comes back AMBIGUOUS with its candidates; "1 Main Street" comes back NO_MATCH with the note
`need_zip_city_or_county`. Claude can retry the ambiguous row by geocoding the candidate you pick.

For more than a few hundred rows, use a [batch file](https://geocoder.mollusk.io/guides/batch-geocode-a-csv)
instead: it is faster and spends no model tokens.

### 2. Enrich leads with parcel data

[`samples/leads.csv`](samples/leads.csv) is a small list of businesses with street addresses.

> For each row of samples/leads.csv, find the parcel with the mollusk resolve_address tool (street, city, state,
> zip). If the answer is unique, get the parcel's facts with get_property_context. Write samples/leads_enriched.csv
> with the original columns plus `parcel_id`, `county_fips`, `land_use`, `year_built`, `building_sqft`,
> `assessed_value` and `latest_permit` (date and short description). Leave a cell empty when a fact is not on
> record, and put the reason in a `note` column for rows whose address resolved to several parcels or none.

`resolve_address` is free; `get_property_context` uses credits when it finds records, so try it on a few rows first.
Each part of the property answer says whether it was found, empty or unavailable: ask Claude to keep that
distinction rather than fill gaps.

### 3. Check a list of coordinates

[`samples/points.csv`](samples/points.csv) has points with the address each one is supposed to be. One is wrong.

> For each row of samples/points.csv, reverse geocode `lat`,`lon` with the mollusk reverse_geocode tool. Compare the
> address found with `claimed_address` (same house number, street and ZIP). Write samples/points_checked.csv with
> `found_address`, `distance_m`, `parcel_id` and `status` = `match`, `nearby` (same street, different number) or
> `mismatch`. List the mismatches with both addresses.

Use this to check store locators, delivery stops or survey points before you publish them.

### Running without prompts for approval

Claude Code asks before each MCP call. To allow the Mollusk tools for a session, start it with
`claude --allowedTools "mcp__mollusk__geocode_batch,mcp__mollusk__reverse_geocode,mcp__mollusk__resolve_address"`,
or add them under `permissions.allow` in `.claude/settings.json`. Authenticate once interactively first; the
sign-in is kept for later sessions, including `claude -p "..."` runs in scripts.

## Tests

`tests/test_readme.py` checks that this page's commands and config match the server's published endpoint, that no
key or header appears in them, and that the server still advertises its OAuth sign-in. CI runs it with
`python -m pytest tests`.

## License

MIT, see [LICENSE](../LICENSE).
