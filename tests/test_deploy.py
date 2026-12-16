"""Exercise ops/deploy against a temporary origin and a fake docker. Needs no Docker or registry."""

import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "ops" / "deploy"
FAKE_DOCKER = """#!/bin/sh
case "$*" in
    "ps -aq"*) echo "${RUNNING:+container}"; exit ;;
    "inspect -f"*) echo "ghcr.io/jerkeeler/choralcat:$RUNNING"; exit ;;
esac
echo "$VERSION $*" | sed 's/compose -f docker.docker-compose.yml --project-directory . //' >> "$LOG"
case "$*" in *migrate*) echo migrated > data/db.sqlite3 ;; esac
case "$*" in *"${FAIL_ON:-nothing}"*) exit 1 ;; esac
"""


@dataclass
class Server:
    app: Path
    log: Path
    env: dict[str, str]
    old: str
    new: str
    unmerged: str

    def deploy(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        self.log.write_text("")
        return subprocess.run(
            [self.app / "ops" / "deploy", *args], cwd="/", env=self.env | env, capture_output=True, text=True
        )

    @property
    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()

    @property
    def head(self) -> str:
        return git(self.app, "rev-parse", "HEAD")

    @property
    def database(self) -> str:
        return (self.app / "data" / "db.sqlite3").read_text().strip()


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=fixture", "-c", "user.email=fixture@example.com"]
    return subprocess.run(
        ["git", *identity, *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def server(tmp_path: Path) -> Server:
    seed = tmp_path / "seed"
    (seed / "ops").mkdir(parents=True)
    shutil.copy(SCRIPT, seed / "ops")
    (seed / ".gitignore").write_text("/data\n.env\n")
    git(seed, "init", "-q", "-b", "main")
    git(seed, "add", "-A")

    def commit(message: str) -> str:
        git(seed, "commit", "-q", "--allow-empty", "-m", message)
        return git(seed, "rev-parse", "HEAD")

    old, new = commit("old"), commit("new")
    git(seed, "switch", "-q", "-c", "side")
    unmerged = commit("side")

    app = tmp_path / "choralcat"
    git(tmp_path, "clone", "-q", "-b", "main", str(seed), str(app))
    git(app, "reset", "-q", "--hard", old)
    (app / "data" / "backups").mkdir(parents=True)
    (app / "data" / "logs").mkdir()
    (app / "data" / "db.sqlite3").write_text("original")
    (app / ".env").touch()

    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o755)
    log = tmp_path / "log"
    env = os.environ | {"PATH": f"{docker.parent}:{os.environ['PATH']}", "LOG": str(log), "RUNNING": f"sha-{old}"}
    return Server(app, log, env, old, new, unmerged)


def test_deploys_latest_main(server: Server) -> None:
    result = server.deploy()
    assert result.returncode == 0, result.stderr
    assert server.head == server.new
    assert server.calls == [
        f"sha-{server.new} {call}"
        for call in (
            "network inspect choralcat-proxy",
            "config --quiet",
            "pull",
            "stop app celery-worker celery-beat",
            "run --rm app python manage.py migrate",
            "up -d --wait --wait-timeout 90",
        )
    ]
    assert (server.app / "data" / "backups" / f"before_sha-{server.new}.bak").read_text() == "original"
    assert f"Roll back with: ops/deploy {server.old}" in result.stdout


def test_deploys_a_specific_commit(server: Server) -> None:
    assert server.deploy(server.old[:8]).returncode == 0
    assert server.head == server.old
    assert server.calls[-1].startswith(f"sha-{server.old} up")
    assert server.deploy().returncode == 0
    assert server.head == server.new


def test_first_deploy_has_no_previous_release(server: Server) -> None:
    result = server.deploy(RUNNING="")
    assert result.returncode == 0, result.stderr
    assert "no previous release" in result.stdout
    assert "previous=none" in (server.app / "data" / "logs" / "deploys.log").read_text()


@pytest.mark.parametrize(
    "sabotage, reason",
    [
        (lambda s: (s.app / "local.txt").touch(), "local changes"),
        (lambda s: (s.app / ".git" / "deploy.lock").mkdir(), "another deploy"),
        (lambda s: (s.app / ".env").unlink(), "missing .env"),
        (lambda s: (s.app / "data" / "db.sqlite3").unlink(), "missing data/db.sqlite3"),
    ],
)
def test_refuses_an_unready_checkout(server: Server, sabotage: Callable[[Server], None], reason: str) -> None:
    sabotage(server)
    result = server.deploy()
    assert result.returncode != 0
    assert reason in result.stderr
    assert server.calls == []


def test_refuses_commits_that_are_not_on_main(server: Server) -> None:
    assert "is not on origin/main" in server.deploy(server.unmerged).stderr
    assert server.deploy("0000000").returncode != 0
    assert server.calls == []


def test_unpublished_image_leaves_services_running(server: Server) -> None:
    result = server.deploy(FAIL_ON=" pull")
    assert "no image for" in result.stderr
    assert server.calls[-1].endswith(" pull")
    assert not (server.app / ".git" / "deploy.lock").exists()


def test_unhealthy_release_reports_how_to_roll_back(server: Server) -> None:
    result = server.deploy(FAIL_ON="--wait")
    assert result.returncode == 1
    assert f"is unhealthy. Roll back with: ops/deploy {server.old}" in result.stderr


def test_failed_migration_restores_the_previous_release(server: Server) -> None:
    result = server.deploy(FAIL_ON="migrate")
    assert result.returncode == 1
    assert server.database == "original"
    assert server.head == server.old
    assert server.calls[-1] == f"sha-{server.old} up -d"
