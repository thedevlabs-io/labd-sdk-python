from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx

__all__ = [
    "APIConnectionError",
    "APIError",
    "APITimeoutError",
    "AuthenticationError",
    "BadRequestError",
    "InternalServerError",
    "LabdError",
    "NotFoundError",
    "PermissionDeniedError",
    "RateLimitError",
]


class LabdError(Exception):
    pass


class APIError(LabdError):
    """An error from the labd API.

    `status_code` is None when no response arrived, and for an error event inside a stream.
    `request_id` is None when no response arrived.
    """

    def __init__(
        self,
        message: str,
        *,
        request: httpx.Request,
        response: httpx.Response | None = None,
        body: object = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.request = request
        self.response = response
        self.body = body
        self.status_code = None if response is None else response.status_code
        self.request_id = request_id
        error = _error_object(body)
        self.code: str | None = error.get("code")
        self.type: str | None = error.get("type")
        self.param: str | None = error.get("param")


class BadRequestError(APIError):
    pass


class AuthenticationError(APIError):
    pass


class PermissionDeniedError(APIError):
    pass


class NotFoundError(APIError):
    pass


class RateLimitError(APIError):
    pass


class InternalServerError(APIError):
    pass


class APIConnectionError(APIError):
    def __init__(self, *, request: httpx.Request, message: str = "Connection error.") -> None:
        super().__init__(message, request=request)


class APITimeoutError(APIConnectionError):
    def __init__(self, *, request: httpx.Request) -> None:
        super().__init__(request=request, message="Request timed out.")


_STATUS_ERRORS: dict[int, type[APIError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    429: RateLimitError,
}


def status_error(response: httpx.Response) -> APIError:
    """Build the typed error for a response with an error status. Read the response body first."""
    try:
        body: object = response.json()
    except ValueError:
        body = response.text or None
    message = _error_object(body).get("message") or f"Error code: {response.status_code}"
    status = response.status_code
    error_class = InternalServerError if status >= 500 else _STATUS_ERRORS.get(status, APIError)
    request_id = response.headers.get("x-request-id")
    return error_class(message, request=response.request, response=response, body=body, request_id=request_id)


_TYPE_ERRORS: dict[str, type[APIError]] = {
    "invalid_request_error": BadRequestError,
    "authentication_error": AuthenticationError,
    "permission_error": PermissionDeniedError,
    "not_found_error": NotFoundError,
    "rate_limit_error": RateLimitError,
    "api_error": InternalServerError,
}


def stream_error(body: object, response: httpx.Response) -> APIError:
    """Build the typed error for an error event that arrives after a stream started. The error type picks the class."""
    error = _error_object(body)
    error_class = _TYPE_ERRORS.get(error.get("type") or "", APIError)
    message = error.get("message") or "The stream failed."
    return error_class(message, request=response.request, body=body, request_id=response.headers.get("x-request-id"))


@contextmanager
def map_transport_errors(request: httpx.Request) -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException as exc:
        raise APITimeoutError(request=request) from exc
    except httpx.TransportError as exc:
        raise APIConnectionError(request=request) from exc


def _error_object(body: object) -> dict[str, Any]:
    """Read the OpenAI shape `{"error": {...}}`, or labd's own `{code, message}` from `/v1/me` and `/v1/usage`."""
    if not isinstance(body, dict):
        return {}
    error = body.get("error")
    return error if isinstance(error, dict) else body
