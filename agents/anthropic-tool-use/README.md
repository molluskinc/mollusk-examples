# Claude tool use with the Mollusk Geocoder (Python)

A small agent on the [Anthropic Messages API](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
with three tools that call the Mollusk Geocoder REST API through the [`mollusk`](https://pypi.org/project/mollusk/)
package:

| Tool | API call | What Claude gets back |
|:--|:--|:--|
| `geocode` | `POST /v1/geocode` | point, code, accuracy, standardized address, corrections, `parcel_id`, candidates when AMBIGUOUS |
| `reverse_geocode` | `POST /v1/reverse` | the address at a point and its distance, optionally the parcel's own address |
| `get_parcel` | `GET /v1/parcels/{parcel_id}` | county, boundary bounding box, buildings (area, height, rooftop) |

The loop in [`agent.py`](agent.py) is the plain tool-use loop: send the conversation, run the tools Claude asks for,
send every result of that turn back in one message, stop when Claude answers in text. API errors go back to
Claude as `is_error` tool results so it can correct itself (for example, pick a candidate of an AMBIGUOUS answer).

## Run it

Python 3.10 or newer.

```sh
cd agents/anthropic-tool-use
pip install -r requirements.txt

export ANTHROPIC_API_KEY=...          # your Anthropic key (or sign in with `ant auth login`)
export MOLLUSK_API_KEY=mgk_test_...   # free at https://accounts.mollusk.io; a test key answers sample data, free

python agent.py "Where is 10 Main St, Springfield, ZZ 00002, and how big are the buildings on its parcel?"
python agent.py "What address is at 30.0002, -139.9989?"
```

A test key (`mgk_test_...`) answers from sample data in an invented state, ZZ, and is never counted: use it to
try the code, then switch to your live key for real US addresses. Each tool call is one lookup on your plan.

Keys come only from the environment. Never put them in code, prompts or tool results.

### Model

The agent uses `claude-opus-5-5`. Set `CLAUDE_MODEL=claude-sonnet-5-5` for a faster, cheaper model. Requests set
`output_config.effort` to `medium`; raise it for harder multi-step work. Thinking is on by default on these models
and is passed back unchanged with the rest of each response.

Requests use the beta endpoint with `fallbacks="default"` (beta `server-side-fallback-2026-07-01`): if a safety
classifier declines a request, the API re-runs it on a fallback model inside the same call. Remove both lines to use
`client.messages.create` without it.

## Mock mode (no keys, no network)

```sh
python agent.py --mock
python agent.py --mock "What address is at 30.0002, -139.9989?"
```

[`mock.py`](mock.py) swaps in a real `mollusk.Client` with a canned HTTP transport and a small scripted stand-in for
the Anthropic client, so the tool code and the loop run end to end. This is what CI runs.

## Tests

```sh
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
python -m pytest tests
```

`tests/test_real_sdk.py` also runs the pinned `anthropic` SDK against a local stub of the Messages API, to check
that the request (tools, beta flag, fallbacks, tool results) serializes as expected.

## License

MIT, see [LICENSE](../LICENSE).
