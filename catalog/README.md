# Integration catalog

Every way to connect to the Mollusk Geocoder (the REST API, batch files, the MCP server, SDKs, compatibility
plugins for existing geocoding libraries, spreadsheet, GIS and workflow tools) is listed in one machine-readable
file:

**https://geocoder.mollusk.io/integrations.json**

The human-readable directory built from the same data is at
[geocoder.mollusk.io/integrations](https://geocoder.mollusk.io/integrations). This repository does not copy the
data: always read the live file, which is updated as integrations are released and re-verified.

## Format

```json
{
  "updated": "YYYY-MM-DD",
  "directory": "https://geocoder.mollusk.io/integrations",
  "integrations": [ { "slug": "rest-api", "name": "REST API", "category": "api", "status": "released", "...": "..." } ]
}
```

Each entry of `integrations` has:

| Field | Type | Meaning |
|:--|:--|:--|
| `slug` | string | Stable ID, e.g. `rest-api`, `mcp` |
| `name` | string | Display name |
| `category` | string | `api`, `ai`, `sdk`, `cli`, `compat`, `gis`, `spreadsheet`, `data-warehouse`, `workflow` |
| `description` | string | One or two sentences |
| `modes` | string[] | What it can do: `forward`, `reverse`, `batch`, `parcel` |
| `setup_steps` | string[] | Ordered steps to get started |
| `requirements` | string[] | What you need first (an account, a key, an app version) |
| `status` | string | `released` or `planned` |
| `version` | string | API or package version, empty when not applicable |
| `docs_url` | string | Guide for this integration |
| `spec_url` | string | Optional; the API contract (OpenAPI) where one applies |
| `source_url`, `package_url`, `marketplace_url` | string | Source code, package registry and app-store pages; empty until published |
| `page` | string | The integration's page in the directory |
| `owner` | string | The Mollusk team that maintains it |
| `last_verified` | string | Date (`YYYY-MM-DD`) the entry was last checked end to end |
| `example`, `note` | string | Optional extra detail |

Treat unknown fields as additive: new optional fields may appear; existing ones keep their meaning. Filter on
`status == "released"` for what works today.

## Use it

```sh
curl -s https://geocoder.mollusk.io/integrations.json \
  | jq -r '.integrations[] | select(.status == "released") | "\(.slug)\t\(.docs_url)"'
```

```python
import json, urllib.request

with urllib.request.urlopen("https://geocoder.mollusk.io/integrations.json") as r:
    catalog = json.load(r)
ai = [i for i in catalog["integrations"] if i["category"] == "ai" and i["status"] == "released"]
```

An agent can read the file to choose how to connect: for example, the `mcp` entry's `setup_steps` say how to add the
MCP server, and the `rest-api` entry's `spec_url` points to the OpenAPI contract for building tools.

Examples in this repository that use these integrations: [`agents/`](../agents) (MCP with Claude Code, Claude tool
use, LangChain tools), [`bigquery/`](../bigquery), [`node-geocoder/`](../node-geocoder), [`php/`](../php),
[`r-tidygeocoder/`](../r-tidygeocoder).
