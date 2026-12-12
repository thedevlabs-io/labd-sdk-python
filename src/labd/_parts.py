from __future__ import annotations

import base64
from pathlib import Path
from typing import Union

from .types import ChatCompletionContentPartFileParam, ChatCompletionContentPartImageParam

__all__ = ["file_part", "image_part"]

Source = Union[str, Path, bytes]

_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def image_part(source: Source, *, media_type: str | None = None) -> ChatCompletionContentPartImageParam:
    """Build an image part from an `https://` or `data:` URL, a file path, or bytes.

    Pass `media_type` for bytes, or for a path that does not end in .png, .jpg, .jpeg, .gif or .webp.
    """
    if isinstance(source, str) and source.startswith(("https://", "http://", "data:")):
        return {"type": "image_url", "image_url": {"url": source}}
    data, name = _read(source)
    media_type = media_type or (name and _IMAGE_TYPES.get(Path(name).suffix.lower()))
    if not media_type:
        raise ValueError(f"Cannot tell the image type of {name or 'the bytes'}. Pass media_type.")
    return {"type": "image_url", "image_url": {"url": _data_url(data, media_type)}}


def file_part(source: Source, *, filename: str | None = None) -> ChatCompletionContentPartFileParam:
    """Build a file part from a file path or bytes. Pass `filename` for bytes.

    labd reads PDF and UTF-8 text. A name that ends in .pdf is sent as a PDF, and any other name as text.
    """
    data, name = _read(source)
    filename = filename or name
    if filename is None:
        raise ValueError("Pass filename when the file comes as bytes.")
    media_type = "application/pdf" if filename.lower().endswith(".pdf") else "text/plain"
    return {"type": "file", "file": {"file_data": _data_url(data, media_type), "filename": filename}}


def _read(source: Source) -> tuple[bytes, str | None]:
    if isinstance(source, bytes):
        return source, None
    path = Path(source)
    return path.read_bytes(), path.name


def _data_url(data: bytes, media_type: str) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode()}"
