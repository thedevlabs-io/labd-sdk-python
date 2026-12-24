"""Request and response types. Requests are TypedDicts; responses are dataclasses built from the JSON.

This module does not use `from __future__ import annotations`. The response parser reads these
annotations at runtime, and Python 3.9 cannot evaluate `X | None` there.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, Optional, TypedDict, Union

__all__ = [
    "ActivityBucket",
    "ChatCompletion",
    "ChatCompletionAssistantMessageParam",
    "ChatCompletionChunk",
    "ChatCompletionContentPartFileParam",
    "ChatCompletionContentPartImageParam",
    "ChatCompletionContentPartParam",
    "ChatCompletionContentPartTextParam",
    "ChatCompletionDeveloperMessageParam",
    "ChatCompletionMessage",
    "ChatCompletionMessageParam",
    "ChatCompletionMessageToolCall",
    "ChatCompletionMessageToolCallParam",
    "ChatCompletionNamedToolChoiceParam",
    "ChatCompletionSystemMessageParam",
    "ChatCompletionToolChoiceOptionParam",
    "ChatCompletionToolMessageParam",
    "ChatCompletionToolParam",
    "ChatCompletionUserMessageParam",
    "Choice",
    "ChoiceDelta",
    "ChoiceDeltaToolCall",
    "ChoiceDeltaToolCallFunction",
    "ChunkChoice",
    "CompletionCreateParams",
    "CompletionUsage",
    "Credits",
    "Effort",
    "FileData",
    "FinishReason",
    "Function",
    "FunctionCallParam",
    "FunctionDefinition",
    "ImageURL",
    "JSONSchema",
    "Model",
    "ModelList",
    "NamedToolChoiceFunction",
    "ResponseFormat",
    "ResponseFormatJSONObject",
    "ResponseFormatJSONSchema",
    "ResponseFormatText",
    "StreamOptions",
    "UsageActivity",
]

Effort = Literal["low", "medium", "high"]
FinishReason = Literal["stop", "length", "tool_calls", "content_filter"]


class ChatCompletionContentPartTextParam(TypedDict):
    type: Literal["text"]
    text: str


class ImageURL(TypedDict):
    url: str
    """An https URL or a `data:` URL."""


class ChatCompletionContentPartImageParam(TypedDict):
    type: Literal["image_url"]
    image_url: ImageURL


class FileData(TypedDict):
    file_data: str
    """The file as a `data:` URL with base64 content. labd reads PDF and plain text."""
    filename: str


class ChatCompletionContentPartFileParam(TypedDict):
    type: Literal["file"]
    file: FileData


ChatCompletionContentPartParam = Union[
    ChatCompletionContentPartTextParam,
    ChatCompletionContentPartImageParam,
    ChatCompletionContentPartFileParam,
]


class ChatCompletionSystemMessageParam(TypedDict):
    role: Literal["system"]
    content: Union[str, Sequence[ChatCompletionContentPartTextParam]]


class ChatCompletionDeveloperMessageParam(TypedDict):
    role: Literal["developer"]
    content: Union[str, Sequence[ChatCompletionContentPartTextParam]]


class ChatCompletionUserMessageParam(TypedDict):
    role: Literal["user"]
    content: Union[str, Sequence[ChatCompletionContentPartParam]]


class FunctionCallParam(TypedDict):
    name: str
    arguments: str
    """The arguments as a JSON string."""


class ChatCompletionMessageToolCallParam(TypedDict):
    id: str
    type: Literal["function"]
    function: FunctionCallParam


class _AssistantMessageRequired(TypedDict):
    role: Literal["assistant"]


class ChatCompletionAssistantMessageParam(_AssistantMessageRequired, total=False):
    content: Optional[Union[str, Sequence[ChatCompletionContentPartTextParam]]]
    tool_calls: Sequence[ChatCompletionMessageToolCallParam]


class ChatCompletionToolMessageParam(TypedDict):
    role: Literal["tool"]
    content: Union[str, Sequence[ChatCompletionContentPartTextParam]]
    tool_call_id: str


ChatCompletionMessageParam = Union[
    ChatCompletionSystemMessageParam,
    ChatCompletionDeveloperMessageParam,
    ChatCompletionUserMessageParam,
    ChatCompletionAssistantMessageParam,
    ChatCompletionToolMessageParam,
]


class _FunctionDefinitionRequired(TypedDict):
    name: str


class FunctionDefinition(_FunctionDefinitionRequired, total=False):
    description: str
    parameters: dict[str, object]
    """The arguments as a JSON Schema object."""
    strict: bool


class ChatCompletionToolParam(TypedDict):
    type: Literal["function"]
    function: FunctionDefinition


class NamedToolChoiceFunction(TypedDict):
    name: str


class ChatCompletionNamedToolChoiceParam(TypedDict):
    type: Literal["function"]
    function: NamedToolChoiceFunction


ChatCompletionToolChoiceOptionParam = Union[Literal["none", "auto", "required"], ChatCompletionNamedToolChoiceParam]


class ResponseFormatText(TypedDict):
    type: Literal["text"]


class ResponseFormatJSONObject(TypedDict):
    type: Literal["json_object"]


class _JSONSchemaRequired(TypedDict):
    name: str
    schema: dict[str, object]


class JSONSchema(_JSONSchemaRequired, total=False):
    description: str
    strict: bool


class ResponseFormatJSONSchema(TypedDict):
    type: Literal["json_schema"]
    json_schema: JSONSchema


ResponseFormat = Union[ResponseFormatText, ResponseFormatJSONObject, ResponseFormatJSONSchema]


class StreamOptions(TypedDict, total=False):
    include_usage: bool
    """Send a last chunk with `usage` for the whole request."""


class _CompletionCreateParamsRequired(TypedDict):
    messages: Sequence[ChatCompletionMessageParam]


class CompletionCreateParams(_CompletionCreateParamsRequired, total=False):
    model: str
    """Defaults to `labd`, the only model."""
    effort: Effort
    max_tokens: int
    max_completion_tokens: int
    stop: Union[str, Sequence[str]]
    response_format: ResponseFormat
    tools: Sequence[ChatCompletionToolParam]
    tool_choice: ChatCompletionToolChoiceOptionParam
    parallel_tool_calls: bool
    stream_options: StreamOptions
    temperature: float
    """Accepted and ignored. labd's models choose their own sampling."""
    top_p: float
    """Accepted and ignored. labd's models choose their own sampling."""
    presence_penalty: float
    """Accepted and ignored. labd's models choose their own sampling."""
    frequency_penalty: float
    """Accepted and ignored. labd's models choose their own sampling."""
    seed: int
    """Accepted and ignored. labd's models choose their own sampling."""
    user: str
    """Accepted and ignored."""


@dataclass
class Credits:
    """The allowance left for the key owner, in the shape of `GET /v1/me`."""

    percent_left: float
    month_percent_left: float
    top_up_bars: list[float]
    resets_at: str
    top_up_url: str


@dataclass
class CompletionUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class Function:
    name: str
    arguments: str
    """The arguments as a JSON string. The model can produce invalid JSON."""


@dataclass
class ChatCompletionMessageToolCall:
    id: str
    type: Literal["function"]
    function: Function


@dataclass
class ChatCompletionMessage:
    role: Literal["assistant"]
    content: Optional[str] = None
    tool_calls: Optional[list[ChatCompletionMessageToolCall]] = None


@dataclass
class Choice:
    index: int
    message: ChatCompletionMessage
    finish_reason: FinishReason


@dataclass
class ChatCompletion:
    id: str
    object: Literal["chat.completion"]
    created: int
    model: str
    choices: list[Choice]
    usage: Optional[CompletionUsage] = None
    credits: Optional[Credits] = None


@dataclass
class ChoiceDeltaToolCallFunction:
    name: Optional[str] = None
    arguments: Optional[str] = None


@dataclass
class ChoiceDeltaToolCall:
    index: int
    id: Optional[str] = None
    type: Optional[Literal["function"]] = None
    function: Optional[ChoiceDeltaToolCallFunction] = None


@dataclass
class ChoiceDelta:
    role: Optional[Literal["assistant"]] = None
    content: Optional[str] = None
    tool_calls: Optional[list[ChoiceDeltaToolCall]] = None


@dataclass
class ChunkChoice:
    index: int
    delta: ChoiceDelta
    finish_reason: Optional[FinishReason] = None


@dataclass
class ChatCompletionChunk:
    id: str
    object: Literal["chat.completion.chunk"]
    created: int
    model: str
    choices: list[ChunkChoice]
    usage: Optional[CompletionUsage] = None
    credits: Optional[Credits] = None
    """Sent on the last chunk only."""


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


@dataclass
class ActivityBucket:
    day: str
    surface: str
    turns: int
    input: int
    output: int


@dataclass
class UsageActivity:
    """The key owner's activity, in the shape of `GET /v1/usage/activity`."""

    days: list[ActivityBucket]
    hours: list[int]
