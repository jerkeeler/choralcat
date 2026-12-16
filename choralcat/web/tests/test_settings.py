import os
import subprocess
import sys

from django.conf import settings
from django.core.files.storage import storages
from storages.backends.s3 import S3Storage
from whitenoise.storage import CompressedManifestStaticFilesStorage


def test_uploads_go_to_object_storage() -> None:
    assert isinstance(storages["default"], S3Storage)


def test_static_files_are_hashed() -> None:
    assert isinstance(storages["staticfiles"], CompressedManifestStaticFilesStorage)


def test_app_starts_with_sentry_enabled() -> None:
    env = os.environ | {"SENTRY_DSN": "https://key@sentry.example.com/1"}
    subprocess.run([sys.executable, "manage.py", "check"], cwd=settings.BASE_DIR, env=env, check=True)
