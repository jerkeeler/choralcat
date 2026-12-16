import io
import zipfile
from urllib.parse import quote

import pytest
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from ..models import Composition, CompositionScore, Organization, Program


@pytest.fixture(autouse=True)
def local_score_storage(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(CompositionScore._meta.get_field("file"), "storage", FileSystemStorage(tmp_path, "/scores/"))


@pytest.fixture
def compositions(org: Organization) -> list[Composition]:
    return [Composition.objects.create(title=f"Piece {s}", slug=f"piece-{s}", organization=org) for s in "ab"]


@pytest.fixture
def program(org: Organization, compositions: list[Composition]) -> Program:
    program = Program.objects.create(title="Christmas", slug="christmas", organization=org)
    for composition in compositions:
        program.add(composition)
    program.save()
    return program


def upload_score(client: Client, slug: str, name: str = "score.pdf", content: bytes = b"pdf bytes"):
    return client.post(f"/catalog/{slug}/upload/score", {"file": SimpleUploadedFile(name, content)})


@pytest.mark.django_db
def test_create_program(logged_in_client: Client, org: Organization) -> None:
    response = logged_in_client.post("/programs/new/", {"title": "Spring", "season": "2022"})
    program = Program.objects.get(title="Spring")
    assert response.status_code == 302
    assert response.url == program.get_absolute_url()
    assert program.organization == org
    assert program.ordering == {"compositions": []}


@pytest.mark.django_db
def test_add_reorder_and_remove(logged_in_client: Client, program: Program, org: Organization) -> None:
    Composition.objects.create(title="Piece c", slug="piece-c", organization=org)

    def ordering() -> list[str]:
        program.refresh_from_db()
        return [c.slug for c in program.compositions_ordered]

    assert logged_in_client.post("/programs/christmas/add/", {"composition_slug": "piece-c"}).status_code == 200
    assert ordering() == ["piece-a", "piece-b", "piece-c"]

    reordered = ["piece-c", "piece-a", "piece-b"]
    assert logged_in_client.post("/programs/christmas/reorder/", {"slug": reordered}).status_code == 200
    assert ordering() == reordered

    assert logged_in_client.post("/programs/christmas/remove/", {"composition_slug": "piece-a"}).status_code == 200
    assert ordering() == ["piece-c", "piece-b"]


@pytest.mark.django_db
def test_score_lifecycle(logged_in_client: Client, compositions: list[Composition], org: Organization) -> None:
    assert upload_score(logged_in_client, "piece-a").status_code == 200
    score = CompositionScore.objects.get(composition=compositions[0])
    assert score.name == "score.pdf"
    assert score.file.name == f"{org.slug}/score.pdf"
    assert score.file.storage.exists(score.file.name)

    response = logged_in_client.get("/catalog/piece-a/score/retrieve")
    assert response["HX-Redirect"] == f"/scores/{quote(org.slug)}/score.pdf"

    assert logged_in_client.delete("/catalog/piece-a/score/score.pdf").status_code == 200
    assert not CompositionScore.objects.exists()
    assert not score.file.storage.exists(f"{org.slug}/score.pdf")


@pytest.mark.django_db
def test_upload_without_a_file_fails(logged_in_client: Client, compositions: list[Composition]) -> None:
    assert logged_in_client.post("/catalog/piece-a/upload/score").status_code == 404


@pytest.mark.django_db
def test_download_contains_scores_in_program_order(logged_in_client: Client, program: Program) -> None:
    upload_score(logged_in_client, "piece-a", content=b"a")
    upload_score(logged_in_client, "piece-b", content=b"b")
    logged_in_client.post("/programs/christmas/reorder/", {"slug": ["piece-b", "piece-a"]})

    response = logged_in_client.get("/programs/christmas/download/")
    assert response["Content-Disposition"] == 'attachment; filename="christmas.zip"'
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert {n: archive.read(n) for n in archive.namelist()} == {
            "000-Piece b.pdf": b"b",
            "001-Piece a.pdf": b"a",
        }
