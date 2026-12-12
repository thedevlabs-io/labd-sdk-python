from __future__ import annotations

import base64
from pathlib import Path

import httpx
import pytest
from conftest import BASE_URL, Replay, make_async_client, make_client

import labd
from labd import file_part, image_part
from labd.types import ActivityBucket, Credits

FIXTURES = Path(__file__).parent / "fixtures"
PIXEL = (FIXTURES / "pixel.png").read_bytes()
ME = {
    "credits": {
        "percentLeft": 42.5,
        "monthPercentLeft": 40,
        "topUpBars": [10, 5],
        "resetsAt": "2026-12-31T18:30:00Z",
        "topUpUrl": "https://example.test/top-up",
    }
}
ACTIVITY = {"days": [{"day": "2026-12-11", "surface": "api", "turns": 3, "input": 120, "output": 80}], "hours": [0, 3]}


def test_image_part_passes_a_url_through() -> None:
    assert image_part("https://example.test/cat.png") == {
        "type": "image_url",
        "image_url": {"url": "https://example.test/cat.png"},
    }


def test_image_part_reads_a_path_into_a_data_url() -> None:
    part = image_part(FIXTURES / "pixel.png")

    assert part["image_url"]["url"] == f"data:image/png;base64,{base64.b64encode(PIXEL).decode()}"


def test_image_part_needs_a_media_type_for_bytes() -> None:
    with pytest.raises(ValueError, match="media_type"):
        image_part(PIXEL)

    assert image_part(PIXEL, media_type="image/png")["image_url"]["url"].startswith("data:image/png;base64,")


def test_file_part_reads_a_path_with_its_name() -> None:
    part = file_part(str(FIXTURES / "notes.txt"))

    assert part == {
        "type": "file",
        "file": {"file_data": "data:text/plain;base64,TGFiIG5vdGVzLgo=", "filename": "notes.txt"},
    }


def test_file_part_sends_any_name_but_pdf_as_text() -> None:
    part = file_part(b"# Title\n", filename="README.md")

    assert part["file"]["file_data"] == "data:text/plain;base64,IyBUaXRsZQo="


def test_file_part_needs_a_filename_for_bytes() -> None:
    with pytest.raises(ValueError, match="filename"):
        file_part(b"%PDF-1.7")

    assert file_part(b"%PDF-1.7", filename="paper.pdf")["file"]["file_data"].startswith("data:application/pdf;base64,")


def test_usage_retrieve_returns_the_credits() -> None:
    replay = Replay(httpx.Response(200, json=ME))

    credits = make_client(replay).usage.retrieve()

    assert credits == Credits(42.5, 40, [10, 5], "2026-12-31T18:30:00Z", "https://example.test/top-up")
    assert str(replay.requests[0].url) == f"{BASE_URL}/me"


def test_usage_reads_labd_error_bodies() -> None:
    revoked = httpx.Response(401, json={"code": "unauthorized", "message": "Sign in first."})

    with pytest.raises(labd.AuthenticationError, match="Sign in first") as caught:
        make_client(Replay(revoked)).usage.retrieve()

    assert caught.value.code == "unauthorized"


def test_usage_activity_sends_the_offset() -> None:
    replay = Replay(httpx.Response(200, json=ACTIVITY))

    activity = make_client(replay).usage.activity(offset=330)

    assert activity.days == [ActivityBucket("2026-12-11", "api", 3, 120, 80)]
    assert activity.hours == [0, 3]
    assert str(replay.requests[0].url) == f"{BASE_URL}/usage/activity?offset=330"


async def test_async_usage() -> None:
    replay = Replay(httpx.Response(200, json=ME), httpx.Response(200, json=ACTIVITY))
    client = make_async_client(replay)

    credits = await client.usage.retrieve()
    activity = await client.usage.activity()

    assert credits.percent_left == 42.5
    assert activity.days[0].surface == "api"
    assert str(replay.requests[1].url) == f"{BASE_URL}/usage/activity"
