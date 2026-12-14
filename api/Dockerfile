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

COPY api/ ./api/
RUN mkdir -p ./backend
COPY backend/__init__.py ./backend/__init__.py
COPY backend/a_maze_ing/ ./backend/a_maze_ing/
COPY backend/fly_in/ ./backend/fly_in/
COPY backend/call_me_maybe/ ./backend/call_me_maybe/
COPY backend/order_recovery_agent/__init__.py ./backend/order_recovery_agent/
COPY backend/order_recovery_agent/src/recovery/*.py \
     backend/order_recovery_agent/src/recovery/schema.sql \
     ./backend/order_recovery_agent/src/recovery/
COPY backend/pac_man/ ./backend/pac_man/
COPY backend/rag/ ./backend/rag/
COPY backend/trace_ops_agent/ ./backend/trace_ops_agent/
COPY backend/agent_smith/ ./backend/agent_smith/
RUN mkdir -p ./backend/tap/data
COPY --from=tap-builder /build/backend/tap/target/release/server ./backend/tap/server
COPY backend/tap/data/world.json ./backend/tap/data/world.json
RUN pip install --no-cache-dir ./backend/agent_smith
RUN mkdir -p ./backend/push_swap
COPY --from=builder /build/backend/push_swap/push_swap ./backend/push_swap/push_swap
RUN mkdir -p ./backend/codexion
COPY --from=builder /build/backend/codexion/codexion ./backend/codexion/codexion

RUN find ./backend -type d -name __pycache__ -prune -exec rm -rf {} + \
  && chmod +x ./backend/push_swap/push_swap \
  && chmod +x ./backend/codexion/codexion \
  && chmod +x ./backend/tap/server \
  && chown -R app:app /app

USER app

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
