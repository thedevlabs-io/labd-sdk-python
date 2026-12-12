from __future__ import annotations

import json
from typing import Any

import httpx
from conftest import Replay, make_async_client, make_client

from labd.types import ChatCompletionMessageParam, ChatCompletionToolParam

MESSAGES: list[ChatCompletionMessageParam] = [{"role": "user", "content": "Weather in Pune?"}]
TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {"name": "weather", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}},
    }
]
WEATHER_CALL = {"id": "call_1", "type": "function", "function": {"name": "weather", "arguments": '{"city": "Pune"}'}}


def completion(message: dict[str, Any], finish_reason: str) -> httpx.Response:
    choice = {"index": 0, "message": {"role": "assistant", **message}, "finish_reason": finish_reason}
    body = {"id": "chatcmpl_1", "object": "chat.completion", "created": 1, "model": "labd", "choices": [choice]}
    return httpx.Response(200, json=body)


def asks_for_weather() -> httpx.Response:
    return completion({"content": None, "tool_calls": [WEATHER_CALL]}, "tool_calls")


def answers() -> httpx.Response:
    return completion({"content": "It is 31 °C in Pune."}, "stop")


def test_run_tools_runs_the_handler_and_returns_the_answer() -> None:
    replay = Replay(asks_for_weather(), answers())
    cities: list[str] = []

    def weather(city: str) -> str:
        cities.append(city)
        return "31 °C"

    result = make_client(replay).chat.completions.run_tools(
        messages=MESSAGES, tools=TOOLS, handlers={"weather": weather}
    )

    assert result.choices[0].message.content == "It is 31 °C in Pune."
    assert cities == ["Pune"]
    second = json.loads(replay.requests[1].content)
    assert second["tools"] == TOOLS
    assert second["messages"] == [
        *MESSAGES,
        {"role": "assistant", "content": None, "tool_calls": [WEATHER_CALL]},
        {"role": "tool", "tool_call_id": "call_1", "content": "31 °C"},
    ]
    assert MESSAGES == [{"role": "user", "content": "Weather in Pune?"}]


def test_run_tools_stops_after_max_rounds() -> None:
    replay = Replay(asks_for_weather(), asks_for_weather())
    calls: list[str] = []

    result = make_client(replay).chat.completions.run_tools(
        messages=MESSAGES, tools=TOOLS, handlers={"weather": lambda city: calls.append(city)}, max_rounds=2
    )

    assert result.choices[0].finish_reason == "tool_calls"
    assert len(replay.requests) == 2
    assert calls == ["Pune"]


def test_run_tools_tells_the_model_about_an_unknown_tool_and_bad_arguments() -> None:
    unknown = {"id": "call_2", "type": "function", "function": {"name": "forecast", "arguments": "{}"}}
    bad_json = {"id": "call_3", "type": "function", "function": {"name": "weather", "arguments": '{"city": '}}
    wrong_calls = completion({"content": None, "tool_calls": [unknown, bad_json]}, "tool_calls")
    replay = Replay(wrong_calls, answers())

    result = make_client(replay).chat.completions.run_tools(
        messages=MESSAGES, tools=TOOLS, handlers={"weather": lambda city: "31 °C"}
    )

    assert result.choices[0].message.content == "It is 31 °C in Pune."
    assert json.loads(replay.requests[1].content)["messages"][-2:] == [
        {"role": "tool", "tool_call_id": "call_2", "content": 'There is no tool "forecast". The tools are: weather.'},
        {
            "role": "tool",
            "tool_call_id": "call_3",
            "content": 'The arguments for "weather" are not valid JSON. Send them as a JSON object.',
        },
    ]


async def test_async_run_tools_awaits_async_handlers_and_sends_json_results() -> None:
    replay = Replay(asks_for_weather(), answers())

    async def weather(city: str) -> dict[str, object]:
        return {"city": city, "celsius": 31}

    result = await make_async_client(replay).chat.completions.run_tools(
        messages=MESSAGES, tools=TOOLS, handlers={"weather": weather}
    )

    assert result.choices[0].message.content == "It is 31 °C in Pune."
    tool_message = json.loads(replay.requests[1].content)["messages"][-1]
    assert json.loads(tool_message["content"]) == {"city": "Pune", "celsius": 31}
