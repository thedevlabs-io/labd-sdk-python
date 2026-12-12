#!/bin/sh
# Build the package, install the wheel in a clean venv, and import it.
set -eu
venv="${1:-.venv-wheel}"
rm -rf dist "$venv"
uv build -q
uv venv -q "$venv"
uv pip install -q --python "$venv" dist/*.whl
"$venv/bin/python" -c "import labd; print('[check-wheel] labd', labd.__version__)"
