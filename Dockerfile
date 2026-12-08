# syntax=docker/dockerfile:1
# Multi-stage image: slim runtime for the API, separate test stage for CI/compose.

# Shared base with Python 3.12 on Debian Bookworm for reproducible builds.
FROM python:3.12-slim-bookworm AS base

# Avoid .pyc files in the image layers.
ENV PYTHONDONTWRITEBYTECODE=1
# Flush logs immediately so container logs show each JSON line.
ENV PYTHONUNBUFFERED=1
# Do not keep pip download caches in the image.
ENV PIP_NO_CACHE_DIR=1
# Skip pip version self-checks during image builds.
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

# Application lives under /app inside the container.
WORKDIR /app

# Runtime stage: API only, non-root.
FROM base AS runtime

# Copy dependency pins first so unchanged requirements reuse the cached layer.
COPY requirements.txt .

# Install runtime dependencies only (no pytest/ruff in the production image).
RUN pip install -r requirements.txt

# Copy the application package (schemas, routers, domain, etc.).
COPY app/ ./app/

# Create a dedicated non-root user with a fixed UID for predictable ownership.
RUN useradd --create-home --uid 10001 appuser

# Drop privileges for the running process.
USER appuser

# Document the port Uvicorn listens on.
EXPOSE 8000

# Healthcheck without curl: use Python urllib against the local health endpoint.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

# Exec-form CMD so signals reach Uvicorn directly (no shell wrapper).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Test stage: install dev deps and run pytest inside Docker when asked.
FROM runtime AS test

# Switch to root only long enough to install test tooling and copy sources.
USER root

# Dev/test dependency pins (includes pytest, coverage, hypothesis, ruff, mypy).
COPY requirements-dev.txt .

# Install the full development set on top of the runtime image.
RUN pip install -r requirements-dev.txt

# Copy tests, SQL fixtures and tool config needed by pytest.
COPY tests/ ./tests/
COPY db/ ./db/
COPY pyproject.toml .

# Give appuser ownership so pytest can write .pytest_cache/.coverage/.hypothesis.
RUN chown -R appuser /app

# Run tests as the same non-root user as production.
USER appuser

# Default command for `docker compose --profile test run --rm tests`.
CMD ["python", "-m", "pytest", "--cov", "--cov-report=term-missing"]
