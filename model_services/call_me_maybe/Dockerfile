# syntax=docker/dockerfile:1

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models/huggingface \
    TRANSFORMERS_CACHE=/models/huggingface

WORKDIR /app

RUN addgroup --system app \
  && adduser --system --ingroup app app \
  && mkdir -p /models/huggingface \
  && chown -R app:app /models /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
  && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
  && pip install --no-cache-dir -r requirements.txt \
  && python -c "import torch; assert torch.version.cuda is None, torch.version.cuda"

COPY app/ ./app/

RUN chown -R app:app /app

USER app

LABEL org.opencontainers.image.title="Qwen3-0.6B" \
      org.opencontainers.image.description="Shared CPU inference service for Qwen/Qwen3-0.6B" \
      org.opencontainers.image.source="https://github.com/callmeeric5/distillation-studio"

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
