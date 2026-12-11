from __future__ import annotations

import inspect
from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal, overload

from ._chat_stream import AsyncChatCompletionStreamManager, ChatCompletionStreamManager
from ._models import construct
from ._streaming import AsyncStream, Stream
from ._tools import DEFAULT_MAX_ROUNDS, ToolHandler, assistant_message, call_handler, tool_calls_to_run, tool_message
from .types import ChatCompletion, CompletionCreateParams

if TYPE_CHECKING:
    from typing_extensions import Unpack

    from ._client import AsyncLabd, Labd

_PATH = "/chat/completions"


def _completion_body(params: CompletionCreateParams, *, stream: bool) -> dict[str, object]:
    body: dict[str, object] = {"model": "labd", **params}
    if stream:
        body["stream"] = True
    return body


class Completions:
    def __init__(self, client: Labd) -> None:
        self._client = client

    @overload
    def create(self, *, stream: Literal[False] = False, **params: Unpack[CompletionCreateParams]) -> ChatCompletion: ...

    @overload
    def create(self, *, stream: Literal[True], **params: Unpack[CompletionCreateParams]) -> Stream: ...

    @overload
    def create(self, *, stream: bool, **params: Unpack[CompletionCreateParams]) -> ChatCompletion | Stream: ...

    def create(self, *, stream: bool = False, **params: Unpack[CompletionCreateParams]) -> ChatCompletion | Stream:
        body = _completion_body(params, stream=stream)
        if stream:
            request = self._client._build_request("POST", _PATH, json=body)
            return Stream(self._client._send(request, stream=True))
        return construct(ChatCompletion, self._client._request_json("POST", _PATH, json=body))

    def stream(self, **params: Unpack[CompletionCreateParams]) -> ChatCompletionStreamManager:
        """Stream a completion as events. Use the result in a `with` block."""
        return ChatCompletionStreamManager(lambda: self.create(stream=True, **params))

    def run_tools(
        self,
        *,
        handlers: Mapping[str, ToolHandler],
        max_rounds: int = DEFAULT_MAX_ROUNDS,
        **params: Unpack[CompletionCreateParams],
    ) -> ChatCompletion:
        """Call the model, run the tools it asks for, and repeat until it answers or `max_rounds` calls are made.

        Return the last completion. After `max_rounds`, its `finish_reason` can still be `tool_calls`.
        """
        messages = params["messages"] = list(params["messages"])
        rounds = 1
        while True:
            completion = self.create(**params)
            calls = tool_calls_to_run(completion, rounds, max_rounds)
            if not calls:
                return completion
            messages.append(assistant_message(completion))
            for call in calls:
                messages.append(tool_message(call, call_handler(handlers, call)))
            rounds += 1


class AsyncCompletions:
    def __init__(self, client: AsyncLabd) -> None:
        self._client = client

    @overload
    async def create(
        self, *, stream: Literal[False] = False, **params: Unpack[CompletionCreateParams]
    ) -> ChatCompletion: ...

    @overload
    async def create(self, *, stream: Literal[True], **params: Unpack[CompletionCreateParams]) -> AsyncStream: ...

    @overload
    async def create(
        self, *, stream: bool, **params: Unpack[CompletionCreateParams]
    ) -> ChatCompletion | AsyncStream: ...

    async def create(
        self, *, stream: bool = False, **params: Unpack[CompletionCreateParams]
    ) -> ChatCompletion | AsyncStream:
        body = _completion_body(params, stream=stream)
        if stream:
            request = self._client._build_request("POST", _PATH, json=body)
            return AsyncStream(await self._client._send(request, stream=True))
        return construct(ChatCompletion, await self._client._request_json("POST", _PATH, json=body))

    def stream(self, **params: Unpack[CompletionCreateParams]) -> AsyncChatCompletionStreamManager:
        """Stream a completion as events. Use the result in an `async with` block."""
        return AsyncChatCompletionStreamManager(lambda: self.create(stream=True, **params))

    async def run_tools(
        self,
        *,
        handlers: Mapping[str, ToolHandler],
        max_rounds: int = DEFAULT_MAX_ROUNDS,
        **params: Unpack[CompletionCreateParams],
    ) -> ChatCompletion:
        """Call the model, run the tools it asks for, and repeat until it answers or `max_rounds` calls are made.

        Handlers can be sync or async. Return the last completion. After `max_rounds`, its `finish_reason` can
        still be `tool_calls`.
        """
        messages = params["messages"] = list(params["messages"])
        rounds = 1
        while True:
            completion = await self.create(**params)
            calls = tool_calls_to_run(completion, rounds, max_rounds)
            if not calls:
                return completion
            messages.append(assistant_message(completion))
            for call in calls:
                result = call_handler(handlers, call)
                messages.append(tool_message(call, await result if inspect.isawaitable(result) else result))
            rounds += 1


class Chat:
    def __init__(self, client: Labd) -> None:
        self.completions = Completions(client)


class AsyncChat:
    def __init__(self, client: AsyncLabd) -> None:
        self.completions = AsyncCompletions(client)
