FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MIGRATION_DIR=/app/database/migrations
WORKDIR /app
COPY backend/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 6 --timeout 45 -r requirements.txt
RUN groupadd --system jebitrade && useradd --system --gid jebitrade --home /app jebitrade
COPY --chown=jebitrade:jebitrade backend/app ./app
COPY --chown=jebitrade:jebitrade database/migrations ./database/migrations
USER jebitrade
EXPOSE 8000
CMD ["sh", "-c", "python -m app.migrate && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
