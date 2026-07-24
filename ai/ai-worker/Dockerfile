# syntax=docker/dockerfile:1.7

FROM ghcr.io/astral-sh/uv:0.11.32 AS uv

FROM python:3.12.13-slim-trixie AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /opt/liveclass

COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --no-install-project

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --no-editable \
        --reinstall-package liveclass-ai-worker

FROM builder AS cuda-builder

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --extra embedding --no-editable \
        --reinstall-package liveclass-ai-worker

FROM python:3.12.13-slim-trixie AS runtime-base

ENV PATH="/opt/liveclass/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/var/cache/liveclass/huggingface

RUN groupadd --gid 10001 liveclass \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin liveclass \
    && mkdir -p /var/cache/liveclass/huggingface \
    && chown --recursive 10001:10001 /var/cache/liveclass

WORKDIR /opt/liveclass

USER 10001:10001

STOPSIGNAL SIGTERM

FROM runtime-base AS migration-runtime

COPY --from=builder --chown=10001:10001 /opt/liveclass/.venv ./.venv
COPY --from=builder --chown=10001:10001 /opt/liveclass/migrations ./migrations
COPY --from=builder --chown=10001:10001 /opt/liveclass/alembic.ini ./alembic.ini

CMD ["python", "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"]

FROM runtime-base AS cuda-runtime

ENV AI_WORKER_MANAGEMENT_HOST=0.0.0.0 \
    AI_WORKER_MANAGEMENT_PORT=8011

COPY --from=cuda-builder --chown=10001:10001 /opt/liveclass/.venv ./.venv
COPY --from=cuda-builder --chown=10001:10001 /opt/liveclass/migrations ./migrations
COPY --from=cuda-builder --chown=10001:10001 /opt/liveclass/alembic.ini ./alembic.ini

EXPOSE 8011

HEALTHCHECK --interval=15s --timeout=3s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8011/readyz', timeout=2).close()"]

CMD ["python", "-m", "app.main"]
