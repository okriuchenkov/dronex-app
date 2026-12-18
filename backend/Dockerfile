FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Bytecode at build time: a Render wake-up is a fresh container, and compiling on import cost most of the
# start (#253).
ENV UV_COMPILE_BYTECODE=1
RUN uv sync --frozen --no-dev
COPY . .
RUN python -m compileall -q app
ENV PATH="/app/.venv/bin:$PATH"
# --no-proxy-headers: the client IP (attempt limits) is the connection address, X-Forwarded-For is not trusted
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
