"""Finding citations retain contiguous URLs and correct author punctuation."""

from html.parser import HTMLParser

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from fiches.models.content.finding import Finding


class CitationText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


@pytest.mark.django_db
@pytest.mark.parametrize("secure", [False, True])
@pytest.mark.parametrize("two_authors", [False, True])
def test_finding_citation_url_and_author_punctuation(client, secure, two_authors):
    author = User.objects.create(username="alice", first_name="Alice", last_name="Example")
    second = User.objects.create(username="bob", first_name="Bob", last_name="Example") if two_authors else None
    finding = Finding.objects.create(
        title="Une trouvaille <em>citée</em>", author=author, author2=second, published=True
    )

    response = client.get(reverse("finding-description", args=[finding.pk]), secure=secure)

    assert response.status_code == 200
    block = response.content.decode().split('<div class="cite-as">', 1)[1].split("</div>", 1)[0]
    parser = CitationText()
    parser.feed(block)
    copied_text = " ".join("".join(parser.parts).split())
    names = "Alice Example et Bob Example" if two_authors else "Alice Example"
    scheme = "https" if secure else "http"
    assert f"{names}," in copied_text
    assert f"url: {scheme}://testserver{reverse('finding-display', args=[finding.pk])}" in copied_text
    assert "Example ," not in copied_text
    assert "&lt;em&gt;citée&lt;/em&gt;" in block
    finding.refresh_from_db()
    assert finding.title == "Une trouvaille <em>citée</em>"
