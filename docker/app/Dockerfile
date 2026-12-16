FROM node:24-slim AS assets
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY frontend/ frontend/
# Tailwind scans the templates and Python files for class names
COPY choralcat/ choralcat/
RUN npm run prod

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/app/venv \
    PATH=/app/venv/bin:$PATH

WORKDIR /app/code
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-cache

COPY . .
COPY --from=assets /build/static static/
RUN mkdir -p data/logs/celery data/backups && DEBUG=True python manage.py collectstatic --noinput

# Matches app-user on the host, which owns the mounted data directory
RUN groupadd -g 1000 app && useradd -r -u 1000 -g app app-user \
    && chown -R app-user:app data
USER app-user

CMD ["gunicorn", "choralcat.wsgi", "-w=4", "--bind=0.0.0.0:8000", "--no-control-socket"]
