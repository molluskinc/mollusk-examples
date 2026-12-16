# LangChain tools for the Mollusk Geocoder (Python, plain HTTP)

Three [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools) that call the Mollusk Geocoder REST
API with `requests` (no SDK), and a short tool-calling loop that uses them:

| Tool | API call | What the model gets back |
|:--|:--|:--|
| `geocode` | `POST /v1/geocode` | point, code, accuracy, standardized address, corrections, `parcel_id`, candidates when AMBIGUOUS |
| `reverse_geocode` | `POST /v1/reverse` | the address at a point and its distance, optionally the parcel's own address |
| `get_parcel` | `GET /v1/parcels/{parcel_id}` | county, boundary bounding box, buildings (area, height, rooftop) |

[`mollusk_tools.py`](mollusk_tools.py) is the part to copy: `make_tools()` returns ordinary LangChain tools, so they
work with any chat model that supports tool calling (`model.bind_tools(tools)`) and in LangChain or LangGraph agents.
The key goes in the `Authorization: Bearer` header and addresses go in a JSON body, never in a URL. HTTP errors
become `ToolException`s, which LangChain hands back to the model as the tool's answer so it can correct itself.

[`agent.py`](agent.py) runs the loop with Claude through `langchain-anthropic` (`claude-opus-5-5`, or set
`CLAUDE_MODEL=claude-sonnet-5-5`). To use another provider, swap the `ChatAnthropic(...)` line for that provider's
LangChain chat model; nothing else changes.

## Run it

Python 3.11 or newer (langchain-core 1.8 and later need it).

```sh
cd agents/langchain
pip install -r requirements.txt

export ANTHROPIC_API_KEY=...          # for the chat model
export MOLLUSK_API_KEY=mgk_test_...   # free at https://accounts.mollusk.io; a test key answers sample data, free

python agent.py "Where is 10 Main St, Springfield, ZZ 00002, and how big are the buildings on its parcel?"
python agent.py "What address is at 30.0002, -139.9989?"
```

A test key (`mgk_test_...`) answers from sample data in an invented state, ZZ, and is never counted: use it to
try the code, then switch to your live key for real US addresses. Each tool call is one lookup on your plan.

Keys come only from the environment. Never put them in code, prompts or tool results.

## Mock mode (no keys, no network)

```sh
python agent.py --mock
python agent.py --mock "What address is at 30.0002, -139.9989?"
```

[`mock.py`](mock.py) mounts a canned HTTP adapter on the tools' `requests.Session` and swaps in a small scripted
chat model, so the tools and the loop run end to end. This is what CI runs.

## Tests

```sh
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
python -m pytest tests
```

`tests/test_real_model.py` also runs the pinned `ChatAnthropic` against a local stub of the Messages API, to check
that the tools bind and that tool calls and results round-trip.

## License

MIT, see [LICENSE](../LICENSE).
