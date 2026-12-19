FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 \
    SLEEPER_FRONT_OFFICE_CACHE=/tmp/sleeper-cache
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY config.toml ./
RUN uv sync --locked --no-dev
RUN useradd --system --create-home app && chown -R app /app
USER app
# Cloud Run supplies $PORT; SLEEPER_FRONT_OFFICE_TOKEN must be set in the service's environment.
CMD ["sh", "-c", "exec /app/.venv/bin/python -m sleeper_front_office.server --config /app/config.toml --transport http --port ${PORT:-8080}"]
