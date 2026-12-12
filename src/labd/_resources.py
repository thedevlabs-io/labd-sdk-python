from __future__ import annotations

from typing import TYPE_CHECKING

from ._models import construct
from .types import ModelList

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
