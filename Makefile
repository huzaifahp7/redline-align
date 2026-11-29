.PHONY: setup check test quickstart plan requirements

setup:
	uv sync --locked

check:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pytest

test:
	uv run --locked pytest

quickstart:
	uv run --locked redline-align quickstart

plan:
	uv run --locked redline-align plan

requirements:
	uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file requirements.txt
