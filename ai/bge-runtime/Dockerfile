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

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --no-editable --reinstall-package liveclass-bge-runtime

FROM python:3.12.13-slim-trixie AS cuda-runtime

ENV PATH="/opt/liveclass/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/var/cache/liveclass/huggingface

RUN groupadd --gid 10001 liveclass \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin liveclass \
    && mkdir -p /var/cache/liveclass/huggingface \
    && chown --recursive 10001:10001 /var/cache/liveclass

WORKDIR /opt/liveclass

COPY --from=builder --chown=10001:10001 /opt/liveclass/.venv ./.venv

USER 10001:10001

EXPOSE 8020

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=15s --timeout=5s --start-period=15m --retries=10 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8020/readyz', timeout=3).close()"]

CMD ["python", "-m", "app.main"]
