.PHONY: setup check test quickstart plan requirements verify-training paper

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

verify-training:
	uv run --locked python scripts/verify_training.py \
	  --bundle runs/frozen-training-20261203 \
	  --artifacts runs/modal-training-20261203 \
	  --receipt data/study/training.json

paper:
	uv run --locked python scripts/build_paper_assets.py
	cd paper && latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
