FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PORT=8000

WORKDIR /app

COPY pyproject.toml uv.lock ./
ARG UV_DEFAULT_INDEX=https://pypi.org/simple
RUN uv export \
      --frozen \
      --no-dev \
      --no-emit-project \
      --no-annotate \
      --no-header \
      --output-file /tmp/requirements.txt \
    && uv venv /app/.venv \
    && UV_DEFAULT_INDEX="$UV_DEFAULT_INDEX" uv pip install \
      --python /app/.venv/bin/python \
      --require-hashes \
      --requirements /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY docker-entrypoint.sh ./docker-entrypoint.sh

RUN chmod +x ./docker-entrypoint.sh \
    && mkdir -p /app/.data/files /app/.data/import-workbooks /app/.data/exports

EXPOSE 8000

CMD ["./docker-entrypoint.sh"]
