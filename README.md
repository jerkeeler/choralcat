# [choralcat](https://choralcat.org)

This repo contains the code that runs [choralcat.org](https://choralcat.org).
Choralcat is a choral music management system. It is designed for easy
cataloguing, searching, and sorting of choral music. A user builds out their
library of choral music and is then provided with the tools to analyze it and
create programs of music it.

## Development

### Requirements

- Redis (not needed if not using celery)
  - Ensure that authentication is enabled and password is generated, put the password in the .env file
- [uv](https://docs.astral.sh/uv/), which installs Python 3.13
- Node 24

### Setup

1. Clone this repo
2. Install dependencies `make install_dev`
3. Copy `.env.example` to `.env` and fill in actual values
   - All example values should be fine for local development, except if you want to test celery. To test celery locally you must provide a valid REDIS_PASSWORD.
4. Migrate your database `uv run python manage.py migrate`
5. Create a user `uv run python manage.py createsuperuser`
6. Start a separate terminal session and start the JS/CSS development with `npm run dev`
7. Run the Django development server with `uv run python manage.py runserver`
8. Enjoy and start development! Try visiting [localhost:8000](http://localhost:8000) and explore the app!

Optional (setup pre-commit):
1. `uv run pre-commit install`

### Code Formatting

All Python code should be formatted with [Black](https://github.com/psf/black) and [isort](https://pycqa.github.io/isort/index.html).
JavaScript code is not currently automatically formatted.

[pre-commit](https://pre-commit.com/) is used to automatically run Black and format
files after committing. Please set it up (see [Setup](#setup)) so that committed
files are all formatted in the same style.

If code is not formatted, CI tests will fail and deploys will be blocked.

### Adding a new dependency

Run `uv add <package>`, or `uv add --dev <package>` for a dev dependency. `uv lock --upgrade` picks up new
releases of everything within the limits in [pyproject.toml](./pyproject.toml).

### Commands

#### Staticfiles

`make build` creates the JS/CSS bundle and collects static files. The Docker image runs the same steps, and
[WhiteNoise](https://whitenoise.readthedocs.io) serves the result.

#### Celery

Celery is used for performing async tasks in choralcat. It currently does very
little, but is there for added flexibility in the future. Celery is set up to use
Redis as its backend.

```bash
# Run celery locally
uv run celery -A choralcat worker --loglevel=INFO
```

```bash
# Run celery beat locally
uv run celery -A choralcat beat -l INFO
```

#### Redis

```bash
# Start redis server locally
#To restart redis after an upgrade:
brew services restart redis
#Or, if you don't want/need a background service you can just run:
/opt/homebrew/opt/redis/bin/redis-server /opt/homebrew/etc/redis.conf
```


#### Data Migrations

```bash
# Create a new data migration
uv run python manage.py makemigrations --empty data_migrations --name "MyNameHere"
```

### Testing

Run `make build` once so that the static files exist, then `make test`.

## Deployment

GitHub Actions ([view workflow](./.github/workflows/choralcat-actions.yaml)) tests every push. A push to `main` also
publishes `ghcr.io/jerkeeler/choralcat:sha-<commit>`. Nothing deploys automatically.

To deploy, wait for CI to finish on `main`, then run the [deploy script](./ops/deploy) on the server:

```bash
cd /apps/choralcat
ops/deploy          # latest commit on main
ops/deploy <sha>    # a specific commit on main, also how you roll back
```

The script pulls the code and image first, so a missing image leaves the site running. It then stops the app, saves
a copy of the database to `data/backups/before_sha-<commit>.bak`, migrates, and starts the new release. A failed
migration restores that copy and the previous release. Rolling back to an older commit does not undo migrations. If
the old code needs the old schema, stop the app and restore the copy first.

The site runs on the aomstats server. [server-caddy](https://github.com/jerkeeler/server-caddy) terminates TLS and
reaches the app over the external `choralcat-proxy` Docker network.

Compose passes the whole `.env` file to the containers. In production:

- `DEBUG` must be `False`.
- `AWS_LOCATION` must be unset or `uploads`.
- Setting `SENTRY_DSN` turns on Sentry.
