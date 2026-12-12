from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass
from types import TracebackType
from typing import Literal, Union

from ._exceptions import LabdError
from ._streaming import AsyncStream, Stream
from .types import (
    ChatCompletion,
    ChatCompletionChunk,
    ChatCompletionMessage,
    ChatCompletionMessageToolCall,
    Choice,
    ChoiceDeltaToolCall,
    CompletionUsage,
    Credits,
    FinishReason,
    Function,
)

__all__ = [
    "AsyncChatCompletionStream",
    "AsyncChatCompletionStreamManager",
    "ChatCompletionStream",
    "ChatCompletionStreamEvent",
    "ChatCompletionStreamManager",
    "ChunkEvent",
    "ContentDeltaEvent",
    "ContentDoneEvent",
    "FunctionToolCallArgumentsDeltaEvent",
    "FunctionToolCallArgumentsDoneEvent",
]


@dataclass
class ChunkEvent:
    chunk: ChatCompletionChunk
    type: Literal["chunk"] = "chunk"


@dataclass
class ContentDeltaEvent:
    delta: str
    snapshot: str
    """The text so far, with this delta."""
    type: Literal["content.delta"] = "content.delta"


@dataclass
class ContentDoneEvent:
    content: str
    type: Literal["content.done"] = "content.done"


@dataclass
class FunctionToolCallArgumentsDeltaEvent:
    name: str
    index: int
    arguments: str
    """The arguments so far, with this delta."""
    arguments_delta: str
    type: Literal["tool_calls.function.arguments.delta"] = "tool_calls.function.arguments.delta"


@dataclass
class FunctionToolCallArgumentsDoneEvent:
    name: str
    index: int
    arguments: str
    type: Literal["tool_calls.function.arguments.done"] = "tool_calls.function.arguments.done"


ChatCompletionStreamEvent = Union[
    ChunkEvent,
    ContentDeltaEvent,
    ContentDoneEvent,
    FunctionToolCallArgumentsDeltaEvent,
    FunctionToolCallArgumentsDoneEvent,
]


class _CompletionAccumulator:
    """Build the events and the final completion from the chunks. labd sends one choice only."""

    def __init__(self) -> None:
        self._last_chunk: ChatCompletionChunk | None = None
        self._content: str | None = None
        self._content_done = False
        self._tool_calls: dict[int, ChatCompletionMessageToolCall] = {}
        self._open_tool_call: int | None = None
        self._finish_reason: FinishReason | None = None
        self._usage: CompletionUsage | None = None
        self._credits: Credits | None = None

    def add(self, chunk: ChatCompletionChunk) -> list[ChatCompletionStreamEvent]:
        self._last_chunk = chunk
        self._usage = chunk.usage or self._usage
        self._credits = chunk.credits or self._credits
        events: list[ChatCompletionStreamEvent] = [ChunkEvent(chunk)]
        for choice in chunk.choices:
            if choice.delta.content:
                self._content = (self._content or "") + choice.delta.content
                events.append(ContentDeltaEvent(choice.delta.content, self._content))
            for delta in choice.delta.tool_calls or []:
                if delta.index != self._open_tool_call:
                    events.extend(self._finish_content() + self._finish_open_tool_call())
                    self._open_tool_call = delta.index
                events.append(self._add_tool_call_delta(delta))
            if choice.finish_reason:
                self._finish_reason = choice.finish_reason
                events.extend(self._finish_content() + self._finish_open_tool_call())
        return events

    def _add_tool_call_delta(self, delta: ChoiceDeltaToolCall) -> FunctionToolCallArgumentsDeltaEvent:
        call = self._tool_calls.setdefault(
            delta.index, ChatCompletionMessageToolCall(id="", type="function", function=Function("", ""))
        )
        call.id = delta.id or call.id
        arguments_delta = ""
        if delta.function:
            call.function.name += delta.function.name or ""
            arguments_delta = delta.function.arguments or ""
            call.function.arguments += arguments_delta
        return FunctionToolCallArgumentsDeltaEvent(
            call.function.name, delta.index, call.function.arguments, arguments_delta
        )

    def _finish_content(self) -> list[ChatCompletionStreamEvent]:
        """Emit `content.done` once: when the first tool call starts or when the choice finishes."""
        if self._content is None or self._content_done:
            return []
        self._content_done = True
        return [ContentDoneEvent(self._content)]

    def _finish_open_tool_call(self) -> list[ChatCompletionStreamEvent]:
        """Emit `arguments.done` for the open tool call: when the next one starts or when the choice finishes."""
        if self._open_tool_call is None:
            return []
        index, self._open_tool_call = self._open_tool_call, None
        call = self._tool_calls[index]
        return [FunctionToolCallArgumentsDoneEvent(call.function.name, index, call.function.arguments)]

    def final_completion(self) -> ChatCompletion:
        if self._last_chunk is None or self._finish_reason is None:
            raise LabdError("The stream ended before the model finished its reply.")
        tool_calls = [call for _, call in sorted(self._tool_calls.items())]
        message = ChatCompletionMessage(role="assistant", content=self._content, tool_calls=tool_calls or None)
        return ChatCompletion(
            id=self._last_chunk.id,
            object="chat.completion",
            created=self._last_chunk.created,
            model=self._last_chunk.model,
            choices=[Choice(index=0, message=message, finish_reason=self._finish_reason)],
            usage=self._usage,
            credits=self._credits,
        )


class ChatCompletionStream:
    """Iterate to get events. `text_stream` gives the text deltas only."""

    def __init__(self, stream: Stream) -> None:
        self._stream = stream
        self._accumulator = _CompletionAccumulator()
        self._events = self._iter_events()

    def __iter__(self) -> Iterator[ChatCompletionStreamEvent]:
        return self._events

    @property
    def text_stream(self) -> Iterator[str]:
        return (event.delta for event in self._events if isinstance(event, ContentDeltaEvent))

    def get_final_completion(self) -> ChatCompletion:
        """Read the rest of the stream and return the whole completion."""
        for _ in self._events:
            pass
        return self._accumulator.final_completion()

    def close(self) -> None:
        self._stream.close()

    def _iter_events(self) -> Iterator[ChatCompletionStreamEvent]:
        for chunk in self._stream:
            yield from self._accumulator.add(chunk)


class AsyncChatCompletionStream:
    """Iterate to get events. `text_stream` gives the text deltas only."""

    def __init__(self, stream: AsyncStream) -> None:
        self._stream = stream
        self._accumulator = _CompletionAccumulator()
        self._events = self._iter_events()

    def __aiter__(self) -> AsyncIterator[ChatCompletionStreamEvent]:
        return self._events

    @property
    def text_stream(self) -> AsyncIterator[str]:
        return (event.delta async for event in self._events if isinstance(event, ContentDeltaEvent))

    async def get_final_completion(self) -> ChatCompletion:
        """Read the rest of the stream and return the whole completion."""
        async for _ in self._events:
            pass
        return self._accumulator.final_completion()

    async def close(self) -> None:
        await self._stream.close()

    async def _iter_events(self) -> AsyncIterator[ChatCompletionStreamEvent]:
        async for chunk in self._stream:
            for event in self._accumulator.add(chunk):
                yield event


class ChatCompletionStreamManager:
    """Send the request when the `with` block starts, and close the stream when it ends."""

    _stream: ChatCompletionStream

    def __init__(self, open_stream: Callable[[], Stream]) -> None:
        self._open_stream = open_stream

    def __enter__(self) -> ChatCompletionStream:
        self._stream = ChatCompletionStream(self._open_stream())
        return self._stream

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self._stream.close()


class AsyncChatCompletionStreamManager:
    """Send the request when the `async with` block starts, and close the stream when it ends."""

    _stream: AsyncChatCompletionStream

    def __init__(self, open_stream: Callable[[], Awaitable[AsyncStream]]) -> None:
        self._open_stream = open_stream

    async def __aenter__(self) -> AsyncChatCompletionStream:
        self._stream = AsyncChatCompletionStream(await self._open_stream())
        return self._stream

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self._stream.close()
