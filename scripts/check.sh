#!/usr/bin/env bash
# CI locale : lint, format, typage, tests.
set -euo pipefail
cd "$(dirname "$0")/.."
ruff check src tests
ruff format --check src tests
mypy
pytest
