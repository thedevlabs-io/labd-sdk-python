# labd Python SDK

The Python client for the labd API. It gives `Labd` and `AsyncLabd` clients for chat completions, streaming, tool calls, images and files, and your usage. The API follows the OpenAI Chat Completions format, so the names match the OpenAI Python SDK.

Python 3.9 or later. The only runtime dependency is `httpx`. The documentation is at <https://docs.thedevlabs.io>.

## Install

```sh
pip install labd
# or
uv add labd
```

Sign in to labd and create an API key at <https://learn.thedevlabs.io/developer>. The key starts with `labd_`. Put it in the environment:

```sh
export LABD_API_KEY="labd_..."
```

Every call is charged to the key owner's monthly allowance.

## Quick start

```python
from labd import Labd

client = Labd()  # reads LABD_API_KEY

completion = client.chat.completions.create(
    messages=[{"role": "user", "content": "Explain a Python decorator in two sentences."}],
)
print(completion.choices[0].message.content)
```

`model` defaults to `"labd"`, the only model. labd staff choose the model behind it. You can set `effort` to `"low"`, `"medium"` or `"high"`. labd accepts `temperature`, `top_p`, `presence_penalty`, `frequency_penalty`, `seed` and `user` and ignores them, because its models choose their own sampling.

The async client has the same methods:

```python
import asyncio

from labd import AsyncLabd


async def main() -> None:
    async with AsyncLabd() as client:
        completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": "Hello"}],
            effort="low",
        )
        print(completion.choices[0].message.content)


asyncio.run(main())
```

Client options: `api_key` (default `LABD_API_KEY`), `base_url` (default `LABD_BASE_URL`, then `https://agent.thedevlabs.io/v1`), `timeout` (seconds or an `httpx.Timeout`, default 600), `max_retries` (default 2), and `http_client` (your own `httpx.Client` or `httpx.AsyncClient`, for example for a proxy).

## Streaming

`stream=True` returns the chunks as they arrive. Use `with` so that the connection closes when you stop early.

```python
with client.chat.completions.create(
    messages=[{"role": "user", "content": "Write a haiku about tests."}],
    stream=True,
    stream_options={"include_usage": True},
) as stream:
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            print(chunk.choices[0].delta.content, end="")
```

With `AsyncLabd`, use `async with await client.chat.completions.create(..., stream=True) as stream` and `async for`. Cancel the task to stop it.

If the server fails after the stream started, the iterator raises the typed error that the server sends (for example `InternalServerError`), with its `request_id`. A stream that ends without its last `[DONE]` line raises `APIConnectionError`.

The `stream()` helper gives events and the whole completion at the end:

```python
with client.chat.completions.stream(messages=[{"role": "user", "content": "Hello"}]) as stream:
    for event in stream:
        if event.type == "content.delta":
            print(event.delta, end="")
    completion = stream.get_final_completion()

print(completion.choices[0].message.content)
```

The event types are `chunk`, `content.delta`, `content.done`, `tool_calls.function.arguments.delta` and `tool_calls.function.arguments.done`. `content.done` comes when the first tool call starts or the reply finishes, and each `arguments.done` comes when the next tool call starts or the reply finishes. Use `stream.text_stream` when you want the text only. `get_final_completion()` reads the rest of the stream and joins the content and the tool calls.

## Tools

`run_tools` calls the model, runs your function for each tool call, sends the results back, and repeats until the model answers. Each handler gets the tool arguments as keyword arguments. A `str` result goes to the model as it is; any other result goes as JSON (`None` goes as `null`). If the model calls a tool that is not in `handlers`, or sends arguments that are not a JSON object, the model gets a tool message that says so and the loop goes on, so the model can correct its call. Errors that your handlers raise are not caught.

```python
def get_weather(city: str) -> dict[str, object]:
    return {"city": city, "celsius": 31}


completion = client.chat.completions.run_tools(
    messages=[{"role": "user", "content": "What is the weather in Pune?"}],
    tools=[
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get the current weather for a city.",
                "parameters": {
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                },
            },
        }
    ],
    handlers={"get_weather": get_weather},
    max_rounds=5,
)
print(completion.choices[0].message.content)
```

`max_rounds` (default 10) limits the number of model calls. When the limit stops the loop, the last completion can still have `finish_reason == "tool_calls"`. With `AsyncLabd`, handlers can be sync or async functions.

To run the loop yourself, pass `tools` and `tool_choice` to `create()` and read `message.tool_calls`.

## Images and files

`image_part` and `file_part` build message parts:

```python
from labd import file_part, image_part

completion = client.chat.completions.create(
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "What does this diagram show, and does the paper agree?"},
                image_part("diagram.png"),  # a path, bytes with media_type, or an https URL
                file_part("paper.pdf"),  # a path, or bytes with filename
            ],
        }
    ],
)
```

Only `user` messages take image and file parts. labd reads JPEG, PNG, GIF and WebP images, PDF, and files that are UTF-8 text (such as text, Markdown, CSV or JSON). Paths and bytes are sent as base64 `data:` URLs. `image_part` knows `.png`, `.jpg`, `.jpeg`, `.gif` and `.webp`; for bytes or another suffix, pass `media_type`. `file_part` sends a name that ends in `.pdf` as a PDF and any other file as text. A request is at most 4 MiB, so send a large image as an https URL.

## Usage

```python
credits = client.usage.retrieve()
print(f"{credits.percent_left}% left, resets at {credits.resets_at}")

activity = client.usage.activity(offset=330)  # your time zone in minutes east of UTC (IST is 330)
for day in activity.days:
    print(day.day, day.surface, day.turns)
```

Each completion also has `completion.credits`, the allowance left after that call. With streaming, the last chunk has it. It is `None` when labd answered but could not read the balance after the call.

## Errors and retries

API errors raise subclasses of `labd.APIError`, which has `status_code`, `request_id`, `message`, `code` and `body`:

| Status | Error |
|---|---|
| 400 | `BadRequestError` |
| 401 | `AuthenticationError` |
| 403 | `PermissionDeniedError` |
| 404 | `NotFoundError` |
| 429 | `RateLimitError` (`code == "allowance_exhausted"` when the monthly allowance is used up) |
| 5xx | `InternalServerError` |
| other | `APIError` |

No response raises `APIConnectionError`, and a timeout raises `APITimeoutError`. All errors derive from `labd.LabdError`.

```python
import labd

try:
    client.chat.completions.create(messages=[{"role": "user", "content": "Hi"}])
except labd.RateLimitError as error:
    print("Slow down or top up:", error.message, error.request_id)
except labd.APIError as error:
    print(error.status_code, error.message)
```

The client retries 408, 409, 429 and 5xx responses and connection errors twice by default, with exponential backoff and jitter. It waits for the `Retry-After` header when the server sends one of up to 60 seconds (labd sends 60 on 429 and 503). It does not retry `allowance_exhausted`, and it never retries a stream after the first chunk arrived. An `x-should-retry` header from the server decides first: `false` stops retries (labd sends it when a failed call was already charged), and `true` allows one. Set `max_retries=0` to turn retries off. Retries are logged at INFO on the `labd` logger.

## Use the OpenAI Python SDK instead

labd speaks the OpenAI Chat Completions format, so the OpenAI SDK and tools built on it (LangChain and others) work when you change the base URL:

```python
from openai import OpenAI

client = OpenAI(base_url="https://agent.thedevlabs.io/v1", api_key="labd_...")
completion = client.chat.completions.create(model="labd", messages=[{"role": "user", "content": "Hello"}])
```

Use `model="labd"`. Send `effort` with `extra_body={"effort": "low"}`. The OpenAI SDK keeps the reply's `credits` field as an extra field: `completion.model_extra["credits"]`.

## Development

```sh
uv sync
uv run lefthook install   # lint and type check on commit, tests and build on push
uv run ruff check && uv run ruff format --check
uv run mypy
uv run pytest
sh scripts/check_wheel.sh   # build, install the wheel in a clean venv, import it
```

The tests mock HTTP with `httpx.MockTransport` and make no network calls.

## Release

Nothing publishes from CI. A maintainer publishes to PyPI from their own machine with a PyPI API token.

**Before you start.** Bump `__version__` in `src/labd/_version.py` and the version in `tests/test_package.py` in a PR, and merge it into `develop`. Check that PyPI does not have that version yet.

**Check `develop`.**

```sh
git switch develop && git pull
uv sync --locked
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
sh scripts/check_wheel.sh
```

**Build.** Set `V` to the version in `src/labd/_version.py`. Build in a throwaway venv and check the files:

```sh
V=0.1.0
rm -rf dist .venv-release
uv venv -q --python 3.15 .venv-release
uv pip install -q --python .venv-release build twine
.venv-release/bin/python -m build
.venv-release/bin/twine check --strict dist/*
ls dist   # labd-$V.tar.gz and labd-$V-py3-none-any.whl only
```

**Publish.** `twine upload` asks for the API token. Paste a PyPI token that starts with `pypi-`. For the first upload, the token must have the scope of the whole account, because the `labd` project does not exist yet. After that, use a token for the `labd` project only.

```sh
.venv-release/bin/twine upload dist/*
```

**Tag.** Tag only once PyPI has the version:

```sh
curl -fsS -o /dev/null "https://pypi.org/pypi/labd/$V/json" && git tag "v$V" && git push origin "v$V"
```

If this makes no tag, the upload did not go through, or PyPI has not caught up yet. Wait a minute and run it again.
