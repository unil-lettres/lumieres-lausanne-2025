"""Operation #27: required editorial gender, preserved history, public exclusion."""

import importlib

import pytest
from django.db import connection, models
from django.db.migrations.state import ModelState, ProjectState
from django.urls import reverse
from fiches.models import Biography, Person
from fiches.models.person.biography import BiographyForm

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("value", ["", "X", "HF"])
def test_gender_rejects_missing_or_invalid_values(value):
    form = BiographyForm(data={"gender": value})
    assert not form.is_valid()
    assert "gender" in form.errors


@pytest.mark.parametrize("value", ["H", "F"])
def test_gender_form_persists_explicit_choice(value):
    person = Person.objects.create(name="Gender test")
    form = BiographyForm(data={"gender": value, "archive": "Test archive"}, instance=Biography(person=person))
    assert form.is_valid(), form.errors
    saved = form.save()
    saved.refresh_from_db()
    assert saved.gender == value


def formset_payload(response):
    data = {}
    for key in ["noteFormset", "relationFormset", "societyFormset", "professionFormset"]:
        formset = response.context[key]
        data.update({f"{formset.prefix}-{name}": value for name, value in formset.management_form.initial.items()})
    return data


@pytest.mark.parametrize("continue_editing", [False, True])
def test_editor_versions_gender_and_hides_it_from_public(client, admin_user, continue_editing):
    person = Person.objects.create(name="Gender history test")
    original = Biography.objects.create(person=person, valid=True)
    assert original.gender is None
    client.force_login(admin_user)
    url = reverse("biography-edit", args=[person.pk])
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert html.index("id_death_place") < html.index("id_gender") < html.index("id_nationality")
    assert html.index("id_nationality") < html.index("id_origin") < html.index("id_religion")
    assert "required" in str(response.context["form"]["gender"])
    edit_html = html[html.index('<form method="post" action="" id="bio-form-id"') :].split("</form>", 1)[0]
    assert edit_html.count("<form ") == 1
    data = formset_payload(response)
    rejected = client.post(url, data)
    assert rejected.status_code == 200
    assert "gender" in rejected.context["form"].errors
    assert person.biography_set.count() == 1
    data["gender"] = "F"
    data["archive"] = "Test archive"
    if continue_editing:
        data["__continue"] = "on"
    saved = client.post(url, data)
    assert saved.status_code == 302
    assert saved.url == (url if continue_editing else reverse("biography-display", args=[person.pk]))
    current = person.get_biography()
    assert current.gender == "F"
    assert current.pk != original.pk
    original.refresh_from_db()
    assert original.gender is None
    assert client.get(url).context["form"].initial["gender"] == "F"
    client.logout()
    public = client.get(reverse("biography-display", args=[person.pk]))
    assert public.status_code == 200
    assert "id_gender" not in public.content.decode()
    assert "Genre" not in public.content.decode()
    assert client.post(url, data).status_code == 403


@pytest.mark.django_db(transaction=True)
def test_additive_migration_preserves_unknown_rows_and_can_reverse():
    # Exercise the exact AddField operation against a pre-change table without
    # replaying the repository's non-replayable legacy bootstrap migrations.
    before = ProjectState()
    before.add_model(
        ModelState(
            "fiches",
            "Biography",
            [
                ("id", models.AutoField(primary_key=True)),
                ("marker", models.CharField(max_length=20)),
            ],
            options={"db_table": "gender_migration_probe"},
        )
    )
    old = before.apps.get_model("fiches", "Biography")
    with connection.schema_editor() as editor:
        editor.create_model(old)
    try:
        old.objects.create(marker="preserve")
        operation = importlib.import_module("fiches.migrations.0025_biography_gender").Migration.operations[0]
        after = before.clone()
        operation.state_forwards("fiches", after)
        with connection.schema_editor() as editor:
            operation.database_forwards("fiches", editor, before, after)
        new = after.apps.get_model("fiches", "Biography")
        assert list(new.objects.values_list("marker", "gender")) == [("preserve", None)]
        new.objects.update(gender="H")
        with connection.schema_editor() as editor:
            operation.database_backwards("fiches", editor, after, before)
        assert list(old.objects.values_list("marker", flat=True)) == ["preserve"]
    finally:
        with connection.schema_editor() as editor:
            editor.delete_model(old)


def test_create_biography_requires_gender(client, admin_user):
    person = Person.objects.create(name="New biography test")
    client.force_login(admin_user)
    url = reverse("biography-create", args=[person.pk])
    data = formset_payload(client.get(url))
    data["archive"] = "Test archive"
    rejected = client.post(url, data)
    assert rejected.status_code == 200
    assert "gender" in rejected.context["form"].errors
    assert not person.biography_set.exists()
    data["gender"] = "H"
    assert client.post(url, data).status_code == 302
    assert person.get_biography().gender == "H"
