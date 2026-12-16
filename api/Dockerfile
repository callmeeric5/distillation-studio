# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update \
  && apt-get install -y --no-install-recommends build-essential \
  && rm -rf /var/lib/apt/lists/*

COPY backend/push_swap/ ./backend/push_swap/
RUN make -C backend/push_swap
COPY backend/codexion/ ./backend/codexion/
RUN make -C backend/codexion

FROM rust:1.97-slim-bookworm AS tap-builder

WORKDIR /build/backend/tap

COPY backend/tap/Cargo.toml backend/tap/Cargo.lock ./
COPY backend/tap/src/ ./src/
RUN cargo build --locked --release --no-default-features --bin server

FROM docker:27-cli AS docker-cli

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN addgroup --system app \
  && adduser --system --ingroup app app

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
RUN docker --version

COPY api/requirements.txt .
COPY backend/pac_man/lib/mazegenerator-2.0.1-py3-none-any.whl /tmp/mazegenerator-2.0.1-py3-none-any.whl
RUN pip install --no-cache-dir --upgrade pip \
  && pip install --no-cache-dir -r requirements.txt \
  && pip install --no-cache-dir /tmp/mazegenerator-2.0.1-py3-none-any.whl \
  && rm /tmp/mazegenerator-2.0.1-py3-none-any.whl

# Install the local package before copying frequently edited website code.
COPY backend/agent_smith/ ./backend/agent_smith/
RUN pip install --no-cache-dir ./backend/agent_smith \
  && chown -R app:app /app

# Keep compiled artifacts in independent layers across application releases.
COPY --link --chmod=755 --from=tap-builder /build/backend/tap/target/release/server ./backend/tap/server
COPY --link --chmod=755 --from=builder /build/backend/push_swap/push_swap ./backend/push_swap/push_swap
COPY --link --chmod=755 --from=builder /build/backend/codexion/codexion ./backend/codexion/codexion
COPY --chown=app:app backend/tap/data/world.json ./backend/tap/data/world.json
COPY --chown=app:app backend/__init__.py ./backend/__init__.py
COPY --chown=app:app backend/a_maze_ing/ ./backend/a_maze_ing/
COPY --chown=app:app backend/fly_in/ ./backend/fly_in/
COPY --chown=app:app backend/call_me_maybe/ ./backend/call_me_maybe/
COPY --chown=app:app backend/pac_man/ ./backend/pac_man/
COPY --chown=app:app backend/rag/ ./backend/rag/
COPY --chown=app:app backend/trace_ops_agent/ ./backend/trace_ops_agent/
COPY --chown=app:app backend/order_recovery_agent/__init__.py ./backend/order_recovery_agent/
COPY --chown=app:app backend/order_recovery_agent/src/recovery/*.py \
     backend/order_recovery_agent/src/recovery/schema.sql \
     ./backend/order_recovery_agent/src/recovery/
COPY --chown=app:app backend/ft_transcendence/ ./backend/ft_transcendence/
COPY --chown=app:app api/ ./api/

USER app

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
