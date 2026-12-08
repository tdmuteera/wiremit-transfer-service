# Convenience targets for Linux/macOS reviewers. Every target also has a plain command in the README.

.PHONY: up down reset logs test test-local lint format typecheck queries check

# Build and start API + database, waiting until both are healthy.
up:
	docker compose up -d --build --wait

# Stop containers without deleting the database volume.
down:
	docker compose down

# Wipe the volume then start fresh so schema.sql and seed.sql run again.
reset:
	docker compose down -v
	docker compose up -d --build --wait

# Tail API logs.
logs:
	docker compose logs -f api

# Run the containerised test suite (profile "test").
test:
	docker compose --profile test run --rm tests

# Run tests on the host against a reachable database.
test-local:
	python -m pytest --cov --cov-report=term-missing

# Lint with ruff.
lint:
	ruff check .
	ruff format --check .

# Apply ruff formatting.
format:
	ruff format .

# Strict mypy on app/.
typecheck:
	mypy

# Run the three analytical queries inside the db container.
queries:
	docker compose exec db psql -U wiremit -d wiremit -f /sql/queries.sql

# Full local quality gate.
check: lint typecheck test-local
