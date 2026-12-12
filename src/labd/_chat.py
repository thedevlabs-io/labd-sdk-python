from __future__ import annotations

from typing import TYPE_CHECKING, Literal, overload

from ._chat_stream import AsyncChatCompletionStreamManager, ChatCompletionStreamManager
from ._models import construct
from ._streaming import AsyncStream, Stream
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


class Chat:
    def __init__(self, client: Labd) -> None:
        self.completions = Completions(client)


class AsyncChat:
    def __init__(self, client: AsyncLabd) -> None:
        self.completions = AsyncCompletions(client)
