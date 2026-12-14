.PHONY: run test lint eval
run:
	uv run uvicorn recovery.api:create_app --factory --app-dir src --host 127.0.0.1 --port 8017
test:
	uv run pytest -q
	node --test tests/*.test.cjs
lint:
	uv run ruff check
	uv run ruff format --check
eval:
	PYTHONPATH=src uv run python -m evals.run --split holdout

.PHONY: acceptance
acceptance: test lint
	PYTHONPATH=src:. uv run python tests/acceptance.py "$(DEV_RUN)" "$(HOLDOUT_RUN)"
