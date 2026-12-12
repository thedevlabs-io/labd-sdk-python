from __future__ import annotations

import httpx
import pytest
from conftest import BASE_URL, FAKE_API_KEY, Replay, error_response, make_async_client, make_client

import labd
from labd import Labd

MODELS = {"object": "list", "data": [{"id": "labd", "object": "model", "created": 1, "owned_by": "thedevlabs"}]}


def test_reads_the_key_and_base_url_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LABD_API_KEY", f" {FAKE_API_KEY}\n")
    monkeypatch.setenv("LABD_BASE_URL", "https://staging.labd.test/v1/\n")
    replay = Replay(httpx.Response(200, json=MODELS))
    client = Labd(http_client=httpx.Client(transport=httpx.MockTransport(replay)))

    models = client.models.list()

    assert [model.id for model in models] == ["labd"]
    assert str(replay.requests[0].url) == "https://staging.labd.test/v1/models"
    assert replay.requests[0].headers["authorization"] == f"Bearer {FAKE_API_KEY}"


def test_refuses_to_start_without_an_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LABD_API_KEY", raising=False)

    with pytest.raises(labd.LabdError, match="LABD_API_KEY"):
        Labd()


def test_sends_the_timeout_with_each_request() -> None:
    replay = Replay(httpx.Response(200, json=MODELS))

    make_client(replay, timeout=12.5).models.list()

    assert replay.requests[0].extensions["timeout"] == httpx.Timeout(12.5).as_dict()


@pytest.mark.parametrize(
    ("status", "error_class"),
    [
        (400, labd.BadRequestError),
        (401, labd.AuthenticationError),
        (403, labd.PermissionDeniedError),
        (404, labd.NotFoundError),
        (413, labd.APIError),
        (429, labd.RateLimitError),
        (503, labd.InternalServerError),
    ],
)
def test_maps_error_statuses_to_typed_errors(status: int, error_class: type[labd.APIError]) -> None:
    response = error_response(status, "Nope.", code="some_code", headers={"x-request-id": "req_123"})

    with pytest.raises(error_class) as caught:
        make_client(Replay(response), max_retries=0).models.list()

    assert type(caught.value) is error_class
    assert caught.value.status_code == status
    assert caught.value.request_id == "req_123"
    assert caught.value.message == "Nope."
    assert caught.value.code == "some_code"
    assert caught.value.body == response.json()


def test_retries_a_server_error_then_succeeds(sleeps: list[float]) -> None:
    replay = Replay(error_response(500, "Down."), httpx.Response(200, json=MODELS))

    models = make_client(replay).models.list()

    assert models.data[0].id == "labd"
    assert len(replay.requests) == 2
    assert len(sleeps) == 1
    assert 0.375 <= sleeps[0] <= 0.5


def test_waits_for_retry_after(sleeps: list[float]) -> None:
    limited = error_response(429, "Slow down.", headers={"retry-after": "3"})
    replay = Replay(limited, httpx.Response(200, json=MODELS))

    make_client(replay).models.list()

    assert sleeps == [3.0]


def test_gives_up_after_max_retries(sleeps: list[float]) -> None:
    replay = Replay(*(error_response(503, "Down.") for _ in range(3)))

    with pytest.raises(labd.InternalServerError):
        make_client(replay, max_retries=2).models.list()

    assert len(replay.requests) == 3
    assert len(sleeps) == 2


def test_does_not_retry_a_bad_request(sleeps: list[float]) -> None:
    replay = Replay(error_response(400, "Bad."))

    with pytest.raises(labd.BadRequestError):
        make_client(replay).models.list()

    assert len(replay.requests) == 1
    assert sleeps == []


def test_does_not_retry_when_the_allowance_is_used_up(sleeps: list[float]) -> None:
    exhausted = error_response(429, "Allowance used up.", code="allowance_exhausted", headers={"retry-after": "3"})
    replay = Replay(exhausted)

    with pytest.raises(labd.RateLimitError):
        make_client(replay).models.list()

    assert len(replay.requests) == 1


def test_does_not_retry_when_the_server_says_so(sleeps: list[float]) -> None:
    replay = Replay(error_response(503, "Failed after the charge.", headers={"x-should-retry": "false"}))

    with pytest.raises(labd.InternalServerError):
        make_client(replay).models.list()

    assert len(replay.requests) == 1


def test_retries_a_connection_error(sleeps: list[float]) -> None:
    replay = Replay(httpx.ConnectError("refused"), httpx.Response(200, json=MODELS))

    make_client(replay).models.list()

    assert len(replay.requests) == 2


def test_raises_a_timeout_error_when_every_attempt_times_out(sleeps: list[float]) -> None:
    replay = Replay(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))

    with pytest.raises(labd.APITimeoutError) as caught:
        make_client(replay, max_retries=1).models.list()

    assert caught.value.status_code is None
    assert len(replay.requests) == 2


async def test_async_client_lists_models() -> None:
    replay = Replay(httpx.Response(200, json=MODELS))

    async with make_async_client(replay) as client:
        models = await client.models.list()

    assert models.data[0].owned_by == "thedevlabs"
    assert str(replay.requests[0].url) == f"{BASE_URL}/models"


async def test_async_client_retries_with_retry_after(sleeps: list[float]) -> None:
    limited = error_response(429, "Slow down.", headers={"retry-after": "2"})
    replay = Replay(limited, httpx.Response(200, json=MODELS))

    await make_async_client(replay).models.list()

    assert sleeps == [2.0]
    assert len(replay.requests) == 2


async def test_async_client_maps_errors() -> None:
    replay = Replay(error_response(401, "Bad key.", headers={"x-request-id": "req_9"}))

    with pytest.raises(labd.AuthenticationError) as caught:
        await make_async_client(replay).models.list()

    assert caught.value.request_id == "req_9"


async def test_async_client_raises_a_timeout_error(sleeps: list[float]) -> None:
    replay = Replay(httpx.ConnectTimeout("slow"))

    with pytest.raises(labd.APITimeoutError):
        await make_async_client(replay, max_retries=0).models.list()


async def test_async_client_retries_when_the_server_says_so(sleeps: list[float]) -> None:
    replay = Replay(
        error_response(400, "Try again.", headers={"x-should-retry": "true"}), httpx.Response(200, json=MODELS)
    )

    await make_async_client(replay).models.list()

    assert len(replay.requests) == 2
