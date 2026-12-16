# Mollusk Geocoder for AI agents

Small, tested examples of AI agents that geocode US addresses, reverse geocode points and look up parcels with the
[Mollusk Geocoder](https://geocoder.mollusk.io).

| Folder | What | Needs |
|:--|:--|:--|
| [`mcp-claude-code/`](mcp-claude-code) | Claude Code connected to the Mollusk MCP server, with three ready prompts: clean a CSV of addresses, enrich leads with parcel data, check a list of coordinates | Claude Code, a Mollusk account (sign-in, no key) |
| [`anthropic-tool-use/`](anthropic-tool-use) | Python agent on the Anthropic Messages API; its tools call the REST API through the `mollusk` package | `ANTHROPIC_API_KEY`, `MOLLUSK_API_KEY` |
| [`langchain/`](langchain) | LangChain tools over plain HTTP (`requests`), usable with any tool-calling chat model | a chat model key, `MOLLUSK_API_KEY` |

The two code examples have a `--mock` mode that runs with no keys and no network; CI runs them that way.

A free Mollusk account and API key: [accounts.mollusk.io](https://accounts.mollusk.io). A test key
(`mgk_test_...`) answers from sample data in an invented state, ZZ, and is never counted. Keys are read only from
the environment; never commit them.

Every way to connect, in machine-readable form: [`../catalog`](../catalog).

MIT licensed, see [LICENSE](LICENSE).
