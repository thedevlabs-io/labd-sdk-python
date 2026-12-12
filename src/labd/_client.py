from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from types import TracebackType
from typing import Any, Union

import httpx

from ._chat import AsyncChat, Chat
from ._exceptions import APIConnectionError, APIError, LabdError, map_transport_errors, status_error
from ._resources import AsyncModels, AsyncUsage, Models, Usage
from ._version import __version__

__all__ = ["DEFAULT_BASE_URL", "DEFAULT_MAX_RETRIES", "DEFAULT_TIMEOUT", "AsyncLabd", "Labd"]

DEFAULT_BASE_URL = "https://agent.thedevlabs.io/v1"
DEFAULT_TIMEOUT = httpx.Timeout(600.0, connect=5.0)
DEFAULT_MAX_RETRIES = 2

_INITIAL_RETRY_DELAY = 0.5
_MAX_RETRY_DELAY = 8.0
_MAX_RETRY_AFTER = 60.0
_RETRYABLE_STATUSES = {408, 409, 429}

logger = logging.getLogger("labd")

Timeout = Union[float, httpx.Timeout]


class _BaseClient:
    _http: httpx.Client | httpx.AsyncClient

    def __init__(self, *, api_key: str | None, base_url: str | None, timeout: Timeout, max_retries: int) -> None:
        api_key = api_key or _env("LABD_API_KEY")
        if not api_key:
            raise LabdError("Pass api_key to the client or set the LABD_API_KEY environment variable.")
        self.api_key = api_key
        self.base_url = (base_url or _env("LABD_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    def _build_request(
        self, method: str, path: str, *, json: object = None, params: dict[str, Any] | None = None
    ) -> httpx.Request:
        return self._http.build_request(
            method,
            self.base_url + path,
            json=json,
            params=params,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "User-Agent": f"labd-python/{__version__}",
            },
            timeout=self.timeout,
        )

    def _retry_delay(self, error: APIError, retries_taken: int) -> float:
        """Return the seconds to wait before the next attempt. Raise the error when no retry is allowed."""
        if retries_taken >= self.max_retries or not _is_retryable(error):
            raise error
        retry_after = _retry_after_seconds(error.response)
        if retry_after is not None and 0 <= retry_after <= _MAX_RETRY_AFTER:
            delay = retry_after
        else:
            backoff = min(_INITIAL_RETRY_DELAY * 2**retries_taken, _MAX_RETRY_DELAY)
            delay = backoff * (1 - 0.25 * random.random())
        logger.info("[labd] Retry %s %s in %.2fs: %s", error.request.method, error.request.url, delay, error.message)
        return delay


class Labd(_BaseClient):
    _http: httpx.Client

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: Timeout = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=max_retries)
        self._http = http_client or httpx.Client()
        self.chat = Chat(self)
        self.models = Models(self)
        self.usage = Usage(self)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Labd:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def _request_json(
        self, method: str, path: str, *, json: object = None, params: dict[str, Any] | None = None
    ) -> Any:
        return self._send(self._build_request(method, path, json=json, params=params), stream=False).json()

    def _send(self, request: httpx.Request, *, stream: bool) -> httpx.Response:
        retries_taken = 0
        while True:
            try:
                return self._send_once(request, stream=stream)
            except APIError as error:
                time.sleep(self._retry_delay(error, retries_taken))
            retries_taken += 1

    def _send_once(self, request: httpx.Request, *, stream: bool) -> httpx.Response:
        with map_transport_errors(request):
            response = self._http.send(request, stream=stream)
            if response.is_error:
                response.read()
                raise status_error(response)
        return response


class AsyncLabd(_BaseClient):
    _http: httpx.AsyncClient

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: Timeout = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=max_retries)
        self._http = http_client or httpx.AsyncClient()
        self.chat = AsyncChat(self)
        self.models = AsyncModels(self)
        self.usage = AsyncUsage(self)

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncLabd:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.close()

    async def _request_json(
        self, method: str, path: str, *, json: object = None, params: dict[str, Any] | None = None
    ) -> Any:
        response = await self._send(self._build_request(method, path, json=json, params=params), stream=False)
        return response.json()

    async def _send(self, request: httpx.Request, *, stream: bool) -> httpx.Response:
        retries_taken = 0
        while True:
            try:
                return await self._send_once(request, stream=stream)
            except APIError as error:
                await asyncio.sleep(self._retry_delay(error, retries_taken))
            retries_taken += 1

    async def _send_once(self, request: httpx.Request, *, stream: bool) -> httpx.Response:
        with map_transport_errors(request):
            response = await self._http.send(request, stream=stream)
            if response.is_error:
                await response.aread()
                raise status_error(response)
        return response


def _env(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


def _is_retryable(error: APIError) -> bool:
    should_retry: str | None = None if error.response is None else error.response.headers.get("x-should-retry")
    if should_retry in ("true", "false"):
        return should_retry == "true"
    if isinstance(error, APIConnectionError):
        return True
    if error.code == "allowance_exhausted" or error.status_code is None:
        return False
    return error.status_code in _RETRYABLE_STATUSES or error.status_code >= 500


def _retry_after_seconds(response: httpx.Response | None) -> float | None:
    if response is None:
        return None
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None
