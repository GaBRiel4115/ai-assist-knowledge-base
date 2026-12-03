# Imagem base corporativa (ARC-002). Substitua <registry> pelo ACR da instituição.
ARG BASE_IMAGE=<registry>.azurecr.io/base/python:3.13-slim

FROM ${BASE_IMAGE} AS builder
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM ${BASE_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
COPY --from=builder /app/.venv /app/.venv
COPY src ./src
# Usuário não-root, com UID numérico (runAsNonRoot, ARC-004)
USER 10001
EXPOSE 8080
CMD ["uvicorn", "app_template.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
