from __future__ import annotations

from typing import TYPE_CHECKING

from ._models import construct
from .types import Credits, ModelList, UsageActivity

if TYPE_CHECKING:
    from ._client import AsyncLabd, Labd


class Models:
    def __init__(self, client: Labd) -> None:
        self._client = client

    def list(self) -> ModelList:
        return construct(ModelList, self._client._request_json("GET", "/models"))


class AsyncModels:
    def __init__(self, client: AsyncLabd) -> None:
        self._client = client

    async def list(self) -> ModelList:
        return construct(ModelList, await self._client._request_json("GET", "/models"))


class Usage:
    def __init__(self, client: Labd) -> None:
        self._client = client

    def retrieve(self) -> Credits:
        """Return the allowance left for the key owner."""
        return construct(Credits, self._client._request_json("GET", "/me")["credits"])

    def activity(self, *, offset: int | None = None) -> UsageActivity:
        """Return the activity per day and hour. `offset` is the caller's time zone in minutes east of UTC."""
        return construct(UsageActivity, self._client._request_json("GET", "/usage/activity", params=_offset(offset)))


class AsyncUsage:
    def __init__(self, client: AsyncLabd) -> None:
        self._client = client

    async def retrieve(self) -> Credits:
        """Return the allowance left for the key owner."""
        return construct(Credits, (await self._client._request_json("GET", "/me"))["credits"])

    async def activity(self, *, offset: int | None = None) -> UsageActivity:
        """Return the activity per day and hour. `offset` is the caller's time zone in minutes east of UTC."""
        body = await self._client._request_json("GET", "/usage/activity", params=_offset(offset))
        return construct(UsageActivity, body)


def _offset(offset: int | None) -> dict[str, int] | None:
    return None if offset is None else {"offset": offset}
