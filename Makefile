COMPOSE = docker compose -f docker/docker-compose.yml --project-directory .

install_dev:
	uv sync
	npm ci

build:
	npm run prod
	DEBUG=True uv run python manage.py collectstatic --noinput

check:
	uv run autoflake choralcat/ -c -r --ignore-init-module-imports --remove-all-unused-imports
	uv run isort choralcat/ --profile black --check
	uv run black choralcat/ --check --line-length 120
	uv run mypy choralcat/

mypy:
	uv run mypy choralcat/

test:
	uv run python manage.py makemigrations --check --dry-run
	uv run pytest

docker_build:
	docker build . --tag ghcr.io/jerkeeler/choralcat:dev -f docker/app/Dockerfile

dock_down:
	$(COMPOSE) down

dock_up:
	$(COMPOSE) up -d

dock_migrate:
	$(COMPOSE) run --rm app python manage.py migrate
