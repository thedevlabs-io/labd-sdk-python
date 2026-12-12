"""Request and response types. Requests are TypedDicts; responses are dataclasses built from the JSON.

This module does not use `from __future__ import annotations`. The response parser reads these
annotations at runtime, and Python 3.9 cannot evaluate `X | None` there.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "Model",
    "ModelList",
]


@dataclass
class Model:
    id: str
    object: Literal["model"]
    created: int
    owned_by: str


@dataclass
class ModelList:
    object: Literal["list"]
    data: list[Model]

    def __iter__(self) -> Iterator[Model]:
        return iter(self.data)
