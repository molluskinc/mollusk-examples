"""A LangChain tool-calling agent that geocodes US addresses with the Mollusk Geocoder.

The tools (mollusk_tools.py) call the REST API over plain HTTP. The loop works with any LangChain chat model that
supports tool calling; this file uses Claude through langchain-anthropic.

    export ANTHROPIC_API_KEY=...
    export MOLLUSK_API_KEY=mgk_test_...  # a test key answers sample data in the invented state ZZ, free
    python agent.py "Where is 10 Main St, Springfield, ZZ 00002? How big are the buildings on its parcel?"

    python agent.py --mock "..."         # no keys, no network
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, List, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

from mollusk_tools import make_tools

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")  # or claude-sonnet-5-5
MAX_TURNS = 10

SYSTEM = (
    "You help people work with US addresses and locations. Use the tools to look things up; never guess "
    "coordinates or addresses. Say how precise each result is (its code and accuracy). For AMBIGUOUS answers, list "
    "the candidates or geocode the one the user means by its candidate_id. Mention the attribution lines returned "
    "by the tools at the end of your answer."
)


def run_agent(
    prompt: str, model: BaseChatModel, tools: List[BaseTool], log: Optional[Callable[[str], None]] = None
) -> str:
    llm = model.bind_tools(tools)
    by_name = {t.name: t for t in tools}
    messages: List[BaseMessage] = [SystemMessage(SYSTEM), HumanMessage(prompt)]

    for _ in range(MAX_TURNS):
        ai = llm.invoke(messages)
        messages.append(ai)
        if not ai.tool_calls:
            return str(ai.text)
        for call in ai.tool_calls:
            if log:
                log(f"-> {call['name']}({call['args']})")
            # Invoking a tool with the whole tool call returns a ToolMessage with the matching tool_call_id.
            messages.append(by_name[call["name"]].invoke(call))

    return "Stopped after too many tool turns."


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("prompt", nargs="?", default="Where is 10 Main St, Springfield, ZZ 00002? Describe its parcel.")
    ap.add_argument("--mock", action="store_true", help="no keys or network: scripted model, canned API answers")
    args = ap.parse_args(argv)

    if args.mock:
        from mock import FakeToolModel, mock_http

        model, tools = FakeToolModel(), make_tools(mock_http())
    else:
        if not os.environ.get("MOLLUSK_API_KEY"):
            print("Set MOLLUSK_API_KEY (a free test key works), or run with --mock.", file=sys.stderr)
            return 2
        from langchain_anthropic import ChatAnthropic

        model, tools = ChatAnthropic(model=MODEL, max_tokens=16000), make_tools()

    print(run_agent(args.prompt, model, tools, log=lambda s: print(s, file=sys.stderr)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
