# syntax=docker/dockerfile:1

# ---- builder: install deps + bake the embedding model ----
FROM python:3.14-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf-cache
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
# CPU-only torch: without the extra index, pip pulls the CUDA build (~5+ GB of nvidia/triton wheels)
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
# bake all-MiniLM-L6-v2 into /opt/hf-cache so runtime never downloads
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# ---- runtime: slim image, no build tools ----
FROM python:3.14-slim
ENV HF_HOME=/opt/hf-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/hf-cache /opt/hf-cache
WORKDIR /app
COPY rag/ ./rag/
COPY docs/company/ ./docs/company/
COPY eval/ ./eval/
# non-root user; pre-create the chroma dir so the fresh named volume inherits its ownership
RUN useradd --create-home appuser \
    && mkdir -p /app/.chroma \
    && chown -R appuser:appuser /app /opt/hf-cache
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=40s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
CMD ["uvicorn", "rag.api:app", "--host", "0.0.0.0", "--port", "8000"]
