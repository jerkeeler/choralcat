from datetime import timedelta

import pytest
from django.test import Client

from ..models import Category, Composition, Instrument, Organization, Person, Tag, Topic


@pytest.fixture
def composer(org: Organization) -> Person:
    return Person.objects.create(first_name="Sergei", last_name="Rachmaninoff", organization=org)


@pytest.fixture
def vespers(org: Organization, composer: Person) -> Composition:
    composition = Composition.objects.create(
        title="Vespers", voicing="SATB", time_period="Romantic", organization=org, slug="vespers"
    )
    composition.composers.add(composer)
    composition.categories.add(Category.objects.create(value="Sacred", organization=org))
    composition.tags.add(Tag.objects.create(value="russian", organization=org))
    composition.topics.add(Topic.objects.create(value="Evening", organization=org))
    return composition


@pytest.fixture
def motet(org: Organization) -> Composition:
    return Composition.objects.create(title="Ave María", voicing="TTBB", time_period="Renaissance", organization=org)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "filters, expected",
    [
        ({}, ["Ave María", "Vespers"]),
        ({"search": "maria"}, ["Ave María"]),
        ({"search": "rachman"}, ["Vespers"]),
        ({"search": "sergei"}, ["Vespers"]),
        ({"search": "nothing matches"}, []),
        ({"category": "Sacred"}, ["Vespers"]),
        ({"tags": "russian"}, ["Vespers"]),
        ({"topics": "Evening"}, ["Vespers"]),
        ({"voicings": ["TTBB", "SATB"]}, ["Ave María", "Vespers"]),
        ({"period": "Renaissance"}, ["Ave María"]),
        ({"search": "vespers", "voicings": "TTBB"}, []),
        ({"page": "undefined", "category": "undefined"}, ["Ave María", "Vespers"]),
    ],
)
def test_search(
    logged_in_client: Client, vespers: Composition, motet: Composition, filters: dict, expected: list[str]
) -> None:
    response = logged_in_client.post("/search/catalog/", filters)
    assert response.status_code == 200
    assert [c.title for c in response.context["compositions"]] == expected


@pytest.mark.django_db
def test_search_excludes_other_organizations(logged_in_client: Client, vespers: Composition) -> None:
    Composition.objects.create(title="Vespers", organization=Organization.objects.create(name="Other Choir"))
    response = logged_in_client.post("/search/catalog/", {"search": "vespers"})
    assert list(response.context["compositions"]) == [vespers]


@pytest.mark.django_db
def test_search_paginates(logged_in_client: Client, org: Organization) -> None:
    for i in range(30):
        Composition.objects.create(title=f"Piece {i:02d}", organization=org)
    response = logged_in_client.post("/search/catalog/", {"page": 2})
    assert [c.title for c in response.context["compositions"]] == [f"Piece {i}" for i in range(25, 30)]


@pytest.mark.django_db
def test_create_composition(logged_in_client: Client, org: Organization, composer: Person) -> None:
    tag = Tag.objects.create(value="russian", organization=org)
    piano = Instrument.objects.create(value="Piano", organization=org)
    response = logged_in_client.post(
        "/catalog/new/",
        {
            "title": "Bogoróditse Devo",
            "composers": [composer.pk],
            "duration": "03:15",
            "number_of_voices": 6,
            "rating": 5,
            "tags": [tag.pk],
            "accompaniment": [piano.pk],
        },
    )
    composition = Composition.objects.get(title="Bogoróditse Devo")
    assert response.status_code == 302
    assert response.url == f"/catalog/{composition.slug}/"
    assert composition.slug.startswith("bogoroditse-devo-")
    assert composition.title_unidecode == "Bogoroditse Devo"
    assert composition.duration == timedelta(minutes=3, seconds=15)
    assert composition.organization == org
    assert composition.created_by.username == "test_user"
    assert list(composition.composers.all()) == [composer]
    assert list(composition.tags.all()) == [tag]
    assert list(composition.accompaniment.all()) == [piano]


@pytest.mark.django_db
def test_create_composition_rejects_invalid_rating(logged_in_client: Client) -> None:
    response = logged_in_client.post("/catalog/new/", {"title": "Too good", "rating": 6})
    assert response.status_code == 200
    assert "rating" in response.context["form"].errors
    assert not Composition.objects.filter(title="Too good").exists()


@pytest.mark.django_db
def test_edit_composition_keeps_slug(logged_in_client: Client, vespers: Composition, composer: Person) -> None:
    page = logged_in_client.get("/catalog/vespers/edit/").content.decode()
    assert 'value="Vespers"' in page
    assert "Rachmaninoff, Sergei" in page

    response = logged_in_client.post("/catalog/vespers/edit/", {"title": "All-Night Vigil", "composers": [composer.pk]})
    vespers.refresh_from_db()
    assert response.status_code == 302
    assert (vespers.title, vespers.slug) == ("All-Night Vigil", "vespers")
    assert vespers.updated_by.username == "test_user"


@pytest.mark.django_db
def test_create_person(logged_in_client: Client, org: Organization) -> None:
    response = logged_in_client.post(
        "/people/new/",
        {"first_name": "Clara", "last_name": "Schumann", "birth": "1819-09-13", "non_male_identifying": "on"},
    )
    person = Person.objects.get(last_name="Schumann")
    assert response.status_code == 302
    assert person.organization == org
    assert person.birth.isoformat() == "1819-09-13"
    assert person.non_male_identifying
    assert not person.poc
