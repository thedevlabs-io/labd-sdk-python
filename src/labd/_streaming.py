from __future__ import annotations

import json
from collections.abc import AsyncGenerator, AsyncIterator, Generator, Iterator
from types import TracebackType

import httpx

from ._exceptions import APIError, map_transport_errors
from ._models import construct
from .types import ChatCompletionChunk

__all__ = ["AsyncStream", "Stream"]


class _SSEDecoder:
    """Turn server-sent event lines into chunks. Return a chunk when a blank line ends an event."""

    def __init__(self, request: httpx.Request) -> None:
        self._request = request
        self._data: list[str] = []
        self.done = False

    def decode(self, line: str) -> ChatCompletionChunk | None:
        if line:
            field, _, value = line.partition(":")
            if field == "data":
                self._data.append(value[1:] if value.startswith(" ") else value)
            return None
        if not self._data:
            return None
        data = "\n".join(self._data)
        self._data = []
        if data == "[DONE]":
            self.done = True
            return None
        payload = json.loads(data)
        if "error" in payload:
            message = payload["error"].get("message") or "The stream failed."
            raise APIError(message, request=self._request, body=payload)
        return construct(ChatCompletionChunk, payload)


class Stream:
    """The chunks of a streamed chat completion. Close it to stop the stream and free the connection."""

    def __init__(self, response: httpx.Response) -> None:
        self.response = response
        self._chunks = self._iter_chunks()

    def __iter__(self) -> Iterator[ChatCompletionChunk]:
        return self

    def __next__(self) -> ChatCompletionChunk:
        return next(self._chunks)

    def __enter__(self) -> Stream:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self._chunks.close()
        self.response.close()

    def _iter_chunks(self) -> Generator[ChatCompletionChunk, None, None]:
        decoder = _SSEDecoder(self.response.request)
        with map_transport_errors(self.response.request):
            for line in self.response.iter_lines():
                chunk = decoder.decode(line)
                if chunk is not None:
                    yield chunk
                if decoder.done:
                    break
        self.response.close()


class AsyncStream:
    """The chunks of a streamed chat completion. Close it to stop the stream and free the connection."""

    def __init__(self, response: httpx.Response) -> None:
        self.response = response
        self._chunks = self._iter_chunks()

    def __aiter__(self) -> AsyncIterator[ChatCompletionChunk]:
        return self

    async def __anext__(self) -> ChatCompletionChunk:
        return await self._chunks.__anext__()

    async def __aenter__(self) -> AsyncStream:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.close()

    async def close(self) -> None:
        await self._chunks.aclose()
        await self.response.aclose()

    async def _iter_chunks(self) -> AsyncGenerator[ChatCompletionChunk, None]:
        decoder = _SSEDecoder(self.response.request)
        with map_transport_errors(self.response.request):
            async for line in self.response.aiter_lines():
                chunk = decoder.decode(line)
                if chunk is not None:
                    yield chunk
                if decoder.done:
                    break
        await self.response.aclose()
