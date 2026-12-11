from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from ._exceptions import LabdError
from .types import (
    ChatCompletion,
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageToolCall,
    ChatCompletionToolMessageParam,
)

ToolHandler = Callable[..., Any]
"""A function that takes the tool arguments as keyword arguments. A str result goes to the model as it is;
any other result goes as JSON."""

DEFAULT_MAX_ROUNDS = 10


def tool_calls_to_run(completion: ChatCompletion, rounds: int, max_rounds: int) -> list[ChatCompletionMessageToolCall]:
    """Return the tool calls to run before the next round, or none when the loop must stop."""
    if rounds >= max_rounds:
        return []
    return completion.choices[0].message.tool_calls or []


def assistant_message(completion: ChatCompletion) -> ChatCompletionAssistantMessageParam:
    message = completion.choices[0].message
    return {
        "role": "assistant",
        "content": message.content,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.function.name, "arguments": call.function.arguments},
            }
            for call in message.tool_calls or []
        ],
    }


def call_handler(handlers: Mapping[str, ToolHandler], call: ChatCompletionMessageToolCall) -> Any:
    handler = handlers.get(call.function.name)
    if handler is None:
        raise LabdError(f"The model called the tool {call.function.name!r}, but handlers has no function for it.")
    return handler(**json.loads(call.function.arguments))


def tool_message(call: ChatCompletionMessageToolCall, result: Any) -> ChatCompletionToolMessageParam:
    content = result if isinstance(result, str) else json.dumps(result)
    return {"role": "tool", "tool_call_id": call.id, "content": content}
