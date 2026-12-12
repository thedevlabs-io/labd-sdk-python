"""Run the client against responses that labd-agent's server code sent.

The fixtures come from labd-agent PRs #22, #24, #25 and #26 (12/12/2026). The server tests made the
requests with a mocked model, and the responses were copied as they came: status, headers and body.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import Replay, make_async_client, make_client

import labd
from labd.types import ChatCompletionMessageParam

MESSAGES: list[ChatCompletionMessageParam] = [{"role": "user", "content": "Why?"}]
_RESPONSES: dict[str, dict[str, Any]] = json.loads(
    (Path(__file__).parent / "fixtures" / "server_responses.json").read_text()
)


def server(name: str) -> httpx.Response:
    recorded = _RESPONSES[name]
    return httpx.Response(recorded["status"], headers=recorded["headers"], content=recorded["body"].encode())


def test_completion() -> None:
    completion = make_client(Replay(server("completion"))).chat.completions.create(messages=MESSAGES)

    assert completion.choices[0].message.content == "Hi"
    assert completion.choices[0].finish_reason == "stop"
    assert completion.usage == labd.types.CompletionUsage(1000, 500, 1500)
    assert completion.credits is not None
    assert completion.credits.percent_left == 100


def test_completion_without_credits() -> None:
    completion = make_client(Replay(server("completion_without_credits"))).chat.completions.create(messages=MESSAGES)

    assert completion.choices[0].message.content == "Hi"
    assert completion.credits is None


def test_tool_call_completion() -> None:
    completion = make_client(Replay(server("tool_call_completion"))).chat.completions.create(messages=MESSAGES)

    message = completion.choices[0].message
    assert message.content == "Reading."
    assert message.tool_calls == [
        labd.types.ChatCompletionMessageToolCall(
            "call-1", "function", labd.types.Function("read_file", '{"path":"a.ts"}')
        )
    ]


def test_streamed_completion_with_usage_and_credits() -> None:
    client = make_client(Replay(server("stream_with_usage")))

    with client.chat.completions.stream(messages=MESSAGES, stream_options={"include_usage": True}) as stream:
        text = list(stream.text_stream)
        completion = stream.get_final_completion()

    assert text == ["Hi"]
    assert completion.choices[0].message.content == "Hi"
    assert completion.usage == labd.types.CompletionUsage(1000, 500, 1500)
    assert completion.credits is not None
    assert completion.credits.percent_left == 99


def test_streamed_tool_call_that_arrives_whole() -> None:
    with make_client(Replay(server("tool_call_stream"))).chat.completions.stream(messages=MESSAGES) as stream:
        done = [event for event in stream if isinstance(event, labd.FunctionToolCallArgumentsDoneEvent)]
        completion = stream.get_final_completion()

    assert done == [labd.FunctionToolCallArgumentsDoneEvent("read_file", 0, '{"path":"a.ts"}')]
    assert completion.choices[0].finish_reason == "tool_calls"
    assert completion.choices[0].message.content == "Reading."
    tool_calls = completion.choices[0].message.tool_calls
    assert tool_calls is not None
    assert tool_calls[0].id == "call-1"


def test_model_not_found() -> None:
    with pytest.raises(labd.NotFoundError, match="Use labd") as caught:
        make_client(Replay(server("model_not_found"))).chat.completions.create(messages=MESSAGES, model="gpt-4o")

    assert caught.value.code == "model_not_found"
    assert caught.value.request_id == _RESPONSES["model_not_found"]["headers"]["x-request-id"]


def test_busy_server_is_retried_after_retry_after(sleeps: list[float]) -> None:
    replay = Replay(server("busy"), server("busy"), server("busy"))

    with pytest.raises(labd.InternalServerError) as caught:
        make_client(replay).chat.completions.create(messages=MESSAGES)

    assert sleeps == [60.0, 60.0]
    assert caught.value.code == "upstream"


def test_stream_that_fails_after_it_started(sleeps: list[float]) -> None:
    replay = Replay(server("stream_error"))
    chunks: list[labd.types.ChatCompletionChunk] = []

    with pytest.raises(labd.InternalServerError, match="busy") as caught:
        for chunk in make_client(replay).chat.completions.create(messages=MESSAGES, stream=True):
            chunks.append(chunk)

    assert len(chunks) == 1
    assert caught.value.request_id == _RESPONSES["stream_error"]["headers"]["x-request-id"]
    assert len(replay.requests) == 1


async def test_async_streamed_completion_with_usage_and_credits() -> None:
    client = make_async_client(Replay(server("stream_with_usage")))

    async with client.chat.completions.stream(messages=MESSAGES, stream_options={"include_usage": True}) as stream:
        completion = await stream.get_final_completion()

    assert completion.choices[0].message.content == "Hi"
    assert completion.credits is not None


async def test_async_streamed_tool_call_that_arrives_whole() -> None:
    async with make_async_client(Replay(server("tool_call_stream"))).chat.completions.stream(
        messages=MESSAGES
    ) as stream:
        completion = await stream.get_final_completion()

    tool_calls = completion.choices[0].message.tool_calls
    assert tool_calls is not None
    assert tool_calls[0].function.arguments == '{"path":"a.ts"}'


async def test_async_completion_without_credits() -> None:
    client = make_async_client(Replay(server("completion_without_credits")))

    completion = await client.chat.completions.create(messages=MESSAGES)

    assert completion.credits is None


async def test_async_stream_that_fails_after_it_started() -> None:
    client = make_async_client(Replay(server("stream_error")))

    with pytest.raises(labd.InternalServerError, match="busy"):
        async with await client.chat.completions.create(messages=MESSAGES, stream=True) as stream:
            async for _ in stream:
                pass


async def test_async_busy_server_and_model_not_found(sleeps: list[float]) -> None:
    client = make_async_client(Replay(server("busy"), server("model_not_found")))

    with pytest.raises(labd.NotFoundError):
        await client.chat.completions.create(messages=MESSAGES, model="gpt-4o")

    assert sleeps == [60.0]
