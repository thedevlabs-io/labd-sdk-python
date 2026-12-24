# Work on it and release it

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

**Choose the number.** `labd~=0.1.0` takes 0.1.1 by itself, but not 0.2.0. So a change that can break somebody's code or its type check raises the middle number, and everything else raises the last one.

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
