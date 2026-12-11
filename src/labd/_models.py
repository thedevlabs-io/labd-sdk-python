from __future__ import annotations

import dataclasses
import re
from typing import Any, TypeVar, Union, get_args, get_origin, get_type_hints

_T = TypeVar("_T")
_CAMEL_BOUNDARY = re.compile(r"(?<!^)(?=[A-Z])")
_FIELD_TYPES: dict[type[Any], dict[str, Any]] = {}


def construct(cls: type[_T], data: Any) -> _T:
    """Build a response dataclass from JSON. Convert camelCase keys to snake_case and drop unknown keys."""
    hints = _field_types(cls)
    values = {}
    for key, value in data.items():
        name = _CAMEL_BOUNDARY.sub("_", key).lower()
        if name in hints:
            values[name] = _convert(hints[name], value)
    return cls(**values)


def _field_types(cls: type[Any]) -> dict[str, Any]:
    if cls not in _FIELD_TYPES:
        hints = get_type_hints(cls)
        _FIELD_TYPES[cls] = {field.name: hints[field.name] for field in dataclasses.fields(cls)}
    return _FIELD_TYPES[cls]


def _convert(annotation: Any, value: Any) -> Any:
    if value is None:
        return None
    origin = get_origin(annotation)
    if origin is Union:
        return _convert(next(arg for arg in get_args(annotation) if arg is not type(None)), value)
    if origin is list:
        (item,) = get_args(annotation)
        return [_convert(item, entry) for entry in value]
    if dataclasses.is_dataclass(annotation):
        return construct(annotation, value)  # type: ignore[arg-type]
    return value
