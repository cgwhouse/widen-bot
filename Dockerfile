FROM ghcr.io/astral-sh/uv:0.14.0-python3.15-trixie-slim AS build-amd64


# davey 0.1 has no ready-made ARM version for Python 3.15, so ARM builds need a compiler.
# Remove this stage, and use a single build stage, once pyproject.toml allows davey 0.2.
FROM build-amd64 AS build-arm64

RUN apt-get update && apt-get install --yes --no-install-recommends gcc libc6-dev
COPY --from=rust:1.101-slim-trixie /usr/local/cargo /usr/local/cargo
COPY --from=rust:1.101-slim-trixie /usr/local/rustup /usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo RUSTUP_HOME=/usr/local/rustup PATH="/usr/local/cargo/bin:$PATH"


# Build stage: install WidenBot and its dependencies into /app/.venv
FROM build-${TARGETARCH} AS build

# Compile now for faster startup, and use the image's Python instead of downloading one
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies change less often than our code, so they get their own cached layer
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

COPY README.md ./
COPY src ./src
RUN uv sync --locked --no-editable


# Final stage: only what's needed to run
FROM python:3.15-slim-trixie

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home widenbot
USER widenbot

COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

# Same as Ctrl+C, so the bot leaves voice channels before it stops
STOPSIGNAL SIGINT
CMD ["widenbot"]
