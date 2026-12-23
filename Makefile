.PHONY: check lint test secrets

check: lint secrets test

lint:
	uv run --locked ruff format --check .
	uv run --locked ruff check .
	uv run --locked mypy
	uv run --locked python scripts/check_repo.py

secrets:
	gitleaks git --no-banner --redact .

# loadfile keeps each module's photos on one worker, so they are built once.
test:
	uv run --locked pytest -q -n 4 --dist loadfile
