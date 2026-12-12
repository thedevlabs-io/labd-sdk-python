from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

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
    """Run the handler for the call. Return a message for the model when the name or the arguments are wrong.

    The caller already paid for the round, so the model gets the chance to correct its call.
    """
    name = call.function.name
    handler = handlers.get(name)
    if handler is None:
        return f'There is no tool "{name}". The tools are: {", ".join(handlers)}.'
    try:
        arguments = json.loads(call.function.arguments)
    except json.JSONDecodeError:
        arguments = None
    if not isinstance(arguments, dict):
        return f'The arguments for "{name}" are not valid JSON. Send them as a JSON object.'
    return handler(**arguments)


def tool_message(call: ChatCompletionMessageToolCall, result: Any) -> ChatCompletionToolMessageParam:
    content = result if isinstance(result, str) else json.dumps(result)
    return {"role": "tool", "tool_call_id": call.id, "content": content}
