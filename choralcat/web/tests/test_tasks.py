import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from .. import tasks


@pytest.fixture
def data_dir(monkeypatch, tmp_path: Path) -> Path:
    (tmp_path / "data" / "backups").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tasks, "BACKUP_DIR", str(tmp_path / "data" / "backups"))
    return tmp_path / "data"


def test_backup_copies_database(data_dir: Path) -> None:
    with sqlite3.connect(data_dir / "db.sqlite3") as db:
        db.execute("create table song (title text)")
        db.execute("insert into song values ('Vespers')")
    tasks.backup_sqlite_database()

    (backup,) = (data_dir / "backups").iterdir()
    assert sqlite3.connect(backup).execute("select title from song").fetchall() == [("Vespers",)]


def test_cleanup_removes_only_expired_backups(data_dir: Path) -> None:
    now = datetime.now(timezone.utc)
    old, recent = (
        data_dir / "backups" / tasks.BACKUP_FILENAME.format(now=now - age, dateformat=tasks.BACKUP_FILENAME_DATEFORMAT)
        for age in (timedelta(days=8), timedelta(days=6))
    )
    old.touch()
    recent.touch()
    tasks.cleanup_sqlite_backups()
    assert list((data_dir / "backups").iterdir()) == [recent]
