from __future__ import annotations

from typing import Any

import httpx
import pytest

from labd import AsyncLabd, Labd

FAKE_API_KEY = "labd_test_fake_key"
BASE_URL = "https://labd.test/v1"


class Replay:
    """A mock transport handler that answers with the given responses in order and records each request."""

    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self._responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def make_client(replay: Replay, **options: Any) -> Labd:
    http_client = httpx.Client(transport=httpx.MockTransport(replay))
    return Labd(api_key=FAKE_API_KEY, base_url=BASE_URL, http_client=http_client, **options)


def make_async_client(replay: Replay, **options: Any) -> AsyncLabd:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(replay))
    return AsyncLabd(api_key=FAKE_API_KEY, base_url=BASE_URL, http_client=http_client, **options)


def error_response(
    status: int, message: str, *, code: str | None = None, headers: dict[str, str] | None = None
) -> httpx.Response:
    body = {"error": {"message": message, "type": "test_error", "code": code, "param": None}}
    return httpx.Response(status, json=body, headers=headers)


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record retry delays instead of waiting."""
    delays: list[float] = []

    async def async_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("labd._client.time.sleep", delays.append)
    monkeypatch.setattr("labd._client.asyncio.sleep", async_sleep)
    return delays
