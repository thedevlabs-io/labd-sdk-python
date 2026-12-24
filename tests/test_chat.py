from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
from conftest import Replay, error_response, make_async_client, make_client

import labd

CREDITS = {
    "percentLeft": 80,
    "monthPercentLeft": 75,
    "topUpBars": [],
    "resetsAt": "2026-12-31T18:30:00Z",
    "topUpUrl": "https://example.test/top-up",
}
USAGE = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
MESSAGES: list[labd.types.ChatCompletionMessageParam] = [{"role": "user", "content": "Hi"}]


def chunk(delta: dict[str, Any] | None = None, finish_reason: str | None = None, **extra: Any) -> dict[str, Any]:
    choices = [] if delta is None else [{"index": 0, "delta": delta, "finish_reason": finish_reason}]
    return {
        "id": "chatcmpl_1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "labd",
        "choices": choices,
        **extra,
    }


def event(item: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(item)}\n\n".encode()


def sse(*chunks: dict[str, Any]) -> bytes:
    return b"".join([*(event(item) for item in chunks), b"data: [DONE]\n\n"])


def split(data: bytes, size: int) -> list[bytes]:
    return [data[start : start + size] for start in range(0, len(data), size)]


class RecordingStream(httpx.SyncByteStream, httpx.AsyncByteStream):
    """A response body that yields the given pieces, then raises `fail` if set, and records `close`."""

    def __init__(self, pieces: list[bytes], fail: Exception | None = None) -> None:
        self.pieces = pieces
        self.fail = fail
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        yield from self.pieces
        if self.fail:
            raise self.fail

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for piece in self.pieces:
            yield piece
        if self.fail:
            raise self.fail

    def close(self) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.closed = True


TEXT_STREAM = sse(
    chunk({"role": "assistant", "content": "Hel"}),
    chunk({"content": "lo"}),
    chunk({}, finish_reason="stop"),
    chunk(None, usage=USAGE, credits=CREDITS),
)

TIME_CALL = {"index": 1, "id": "call_2", "type": "function", "function": {"name": "time", "arguments": "{}"}}
TOOL_STREAM = sse(
    chunk({"role": "assistant", "content": "Checking."}),
    chunk({"tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {"name": "weather"}}]}),
    chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"city":'}}]}),
    chunk({"tool_calls": [{"index": 0, "function": {"arguments": ' "Pune"}'}}]}),
    chunk({"tool_calls": [TIME_CALL]}),
    chunk({}, finish_reason="tool_calls"),
)


def test_create_sends_the_params_and_parses_the_completion() -> None:
    completion = {
        "id": "chatcmpl_1",
        "object": "chat.completion",
        "created": 1,
        "model": "labd",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": "call_1", "type": "function", "function": {"name": "weather", "arguments": "{}"}}
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": USAGE,
        "credits": CREDITS,
    }
    replay = Replay(httpx.Response(200, json=completion))

    result = make_client(replay).chat.completions.create(messages=MESSAGES, effort="low", temperature=0.2)

    assert json.loads(replay.requests[0].content) == {
        "model": "labd",
        "messages": MESSAGES,
        "effort": "low",
        "temperature": 0.2,
    }
    tool_calls = result.choices[0].message.tool_calls
    assert tool_calls is not None
    assert tool_calls[0].function.name == "weather"
    assert result.usage == labd.types.CompletionUsage(10, 5, 15)
    assert result.credits is not None
    assert result.credits.percent_left == 80
    assert result.credits.resets_at == "2026-12-31T18:30:00Z"


def test_a_json_schema_format_needs_its_schema_as_labd_does() -> None:
    complete: labd.types.JSONSchema = {"name": "answer", "schema": {"type": "object"}}
    # labd answers 400 to a json_schema without a schema.
    without: labd.types.JSONSchema = {"name": "answer"}  # type: ignore[typeddict-item]
    assert labd.types.JSONSchema.__required_keys__ == complete.keys() != without.keys()


def test_stream_parses_events_split_across_network_chunks() -> None:
    replay = Replay(httpx.Response(200, stream=RecordingStream(split(TEXT_STREAM, 7))))

    with make_client(replay).chat.completions.create(messages=MESSAGES, stream=True) as stream:
        chunks = list(stream)

    assert json.loads(replay.requests[0].content)["stream"] is True
    assert [c.choices[0].delta.content for c in chunks if c.choices] == ["Hel", "lo", None]
    assert chunks[-1].usage == labd.types.CompletionUsage(10, 5, 15)
    assert chunks[-1].credits is not None


def test_closing_a_stream_early_closes_the_response() -> None:
    body = RecordingStream([TEXT_STREAM])
    stream = make_client(Replay(httpx.Response(200, stream=body))).chat.completions.create(
        messages=MESSAGES, stream=True
    )

    first = next(stream)
    stream.close()

    assert first.choices[0].delta.content == "Hel"
    assert body.closed
    assert list(stream) == []


def test_a_stream_is_not_retried_after_it_started(sleeps: list[float]) -> None:
    body = RecordingStream([event(chunk({"content": "Hel"}))], fail=httpx.ReadError("reset"))
    replay = Replay(httpx.Response(200, stream=body))

    with (
        pytest.raises(labd.APIConnectionError),
        make_client(replay).chat.completions.create(messages=MESSAGES, stream=True) as stream,
    ):
        list(stream)

    assert len(replay.requests) == 1
    assert sleeps == []


def test_a_stream_request_is_retried_before_the_stream_starts(sleeps: list[float]) -> None:
    replay = Replay(error_response(503, "Busy."), httpx.Response(200, content=TEXT_STREAM))

    with make_client(replay).chat.completions.create(messages=MESSAGES, stream=True) as stream:
        assert len(list(stream)) == 4

    assert len(replay.requests) == 2


def test_an_error_event_in_the_stream_raises_the_error_for_its_type() -> None:
    error = b'data: {"error": {"message": "Slow down.", "type": "rate_limit_error", "code": "rate_limited"}}\n\n'
    body = RecordingStream([event(chunk({"role": "assistant", "content": ""})) + error])
    replay = Replay(httpx.Response(200, stream=body, headers={"x-request-id": "req_7"}))

    with pytest.raises(labd.RateLimitError, match="Slow down") as caught:
        list(make_client(replay).chat.completions.create(messages=MESSAGES, stream=True))

    assert caught.value.request_id == "req_7"
    assert caught.value.code == "rate_limited"
    assert caught.value.status_code is None
    assert body.closed


def test_a_stream_that_ends_without_done_raises() -> None:
    replay = Replay(httpx.Response(200, content=event(chunk({"content": "Hel"}))))

    with pytest.raises(labd.APIConnectionError, match=r"\[DONE\]"):
        list(make_client(replay).chat.completions.create(messages=MESSAGES, stream=True))


def test_stream_helper_gives_events_and_the_final_completion() -> None:
    replay = Replay(httpx.Response(200, content=TEXT_STREAM))

    with make_client(replay).chat.completions.stream(messages=MESSAGES) as stream:
        events = [event.type for event in stream if event.type != "chunk"]
        completion = stream.get_final_completion()

    assert events == ["content.delta", "content.delta", "content.done"]
    assert completion.choices[0].message.content == "Hello"
    assert completion.choices[0].finish_reason == "stop"
    assert completion.usage == labd.types.CompletionUsage(10, 5, 15)
    assert completion.credits is not None


def test_stream_helper_ends_each_part_when_the_next_starts_and_accumulates_tool_calls() -> None:
    replay = Replay(httpx.Response(200, content=TOOL_STREAM))

    with make_client(replay).chat.completions.stream(messages=MESSAGES) as stream:
        events = [event for event in stream if event.type != "chunk"]
        completion = stream.get_final_completion()

    arguments_delta, arguments_done = "tool_calls.function.arguments.delta", "tool_calls.function.arguments.done"
    assert [(event.type, getattr(event, "index", None)) for event in events] == [
        ("content.delta", None),
        ("content.done", None),
        (arguments_delta, 0),
        (arguments_delta, 0),
        (arguments_delta, 0),
        (arguments_done, 0),
        (arguments_delta, 1),
        (arguments_done, 1),
    ]
    assert events[5] == labd.FunctionToolCallArgumentsDoneEvent("weather", 0, '{"city": "Pune"}')
    message = completion.choices[0].message
    assert message.content == "Checking."
    assert message.tool_calls == [
        labd.types.ChatCompletionMessageToolCall(
            "call_1", "function", labd.types.Function("weather", '{"city": "Pune"}')
        ),
        labd.types.ChatCompletionMessageToolCall("call_2", "function", labd.types.Function("time", "{}")),
    ]


async def test_async_stream_parses_split_events() -> None:
    replay = Replay(httpx.Response(200, stream=RecordingStream(split(TEXT_STREAM, 5))))

    async with await make_async_client(replay).chat.completions.create(messages=MESSAGES, stream=True) as stream:
        chunks = [item async for item in stream]

    assert [c.choices[0].delta.content for c in chunks if c.choices] == ["Hel", "lo", None]


async def test_async_stream_helper_gives_text_and_the_final_completion() -> None:
    replay = Replay(httpx.Response(200, stream=RecordingStream([TEXT_STREAM])))

    async with make_async_client(replay).chat.completions.stream(messages=MESSAGES) as stream:
        text = [delta async for delta in stream.text_stream]
        completion = await stream.get_final_completion()

    assert text == ["Hel", "lo"]
    assert completion.choices[0].message.content == "Hello"


async def test_async_create_parses_the_completion() -> None:
    completion = {
        "id": "chatcmpl_1",
        "object": "chat.completion",
        "created": 1,
        "model": "labd",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hi"}, "finish_reason": "stop"}],
    }
    replay = Replay(httpx.Response(200, json=completion))

    result = await make_async_client(replay).chat.completions.create(messages=MESSAGES)

    assert result.choices[0].message.content == "Hi"


async def test_cancelling_an_async_stream_closes_the_response() -> None:
    received = asyncio.Event()
    never = asyncio.Event()

    class HangingStream(RecordingStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield event(chunk({"content": "Hel"}))
            await never.wait()

    body = HangingStream([])
    client = make_async_client(Replay(httpx.Response(200, stream=body)))

    async def consume() -> None:
        async with await client.chat.completions.create(messages=MESSAGES, stream=True) as stream:
            async for _ in stream:
                received.set()

    task = asyncio.ensure_future(consume())
    await received.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert body.closed
