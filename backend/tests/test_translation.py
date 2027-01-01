"""Sentence translation: cached, on demand, and absent without the extra."""

import pytest

from ll_textreader import starters, translate
from ll_textreader.api import lessons
from ll_textreader.db import connect

TEXT = "Le chat dort. La pluie tombe. Le train part."


class StubTranslator:
    """Stands in for a 450MB model. Counts calls, so caching can be asserted."""

    name = "stub/fr-en"
    calls = 0

    def translate(self, sentences):
        StubTranslator.calls += 1
        return [f"<{s}>" for s in sentences]


@pytest.fixture
def stub(monkeypatch):
    StubTranslator.calls = 0
    monkeypatch.setitem(translate._cache, ("fr", "en"), StubTranslator())
    return StubTranslator


def make(client, text=TEXT):
    return client.post("/api/lessons", json={"text": text, "lang": "fr"}).json()["id"]


def test_a_page_gets_one_translation_per_sentence(client, stub):
    lesson = make(client)
    out = client.get(f"/api/lessons/{lesson}/translation").json()
    assert len(out) == 3
    assert out["0"].startswith("<Le chat dort")


def test_translations_are_kept_not_recomputed(client, stub):
    """The toggle has to be instant the second time."""
    lesson = make(client)
    client.get(f"/api/lessons/{lesson}/translation")
    assert stub.calls == 1
    client.get(f"/api/lessons/{lesson}/translation")
    client.get(f"/api/lessons/{lesson}/translation")
    assert stub.calls == 1


def test_only_the_page_you_are_on_is_translated(client, stub, monkeypatch):
    """A book should not translate itself the moment you flip the switch."""
    monkeypatch.setattr(lessons, "PAGE_TOKENS", 5)
    lesson = make(client)
    first = client.get(f"/api/lessons/{lesson}/translation?page=0").json()
    assert len(first) < 3

    second = client.get(f"/api/lessons/{lesson}/translation?page=1").json()
    assert set(first) & set(second) == set()  # different sentences, no overlap


def test_sentences_are_sliced_from_the_body_not_rebuilt(client, stub):
    """CLAUDE.md rule 2 again: punctuation and spacing must survive."""
    lesson = make(client, "L'eau est froide. Il n'y a personne.")
    out = client.get(f"/api/lessons/{lesson}/translation").json()
    assert "L'eau est froide." in out["0"]
    assert "n'y a personne." in out["1"]


def test_without_the_optional_extra_it_is_unavailable_not_broken(client, monkeypatch):
    lesson = make(client)
    monkeypatch.delitem(translate._cache, ("fr", "en"), raising=False)

    def missing(*a, **k):
        raise translate.Unavailable("uv sync --extra translate")

    monkeypatch.setattr(translate, "get_translator", missing)
    assert client.get(f"/api/lessons/{lesson}/translation").status_code == 503


def test_an_unknown_pair_is_refused_rather_than_guessed(client):
    with pytest.raises(translate.Unavailable):
        translate.get_translator("fr", "de")


def test_every_sentence_of_the_arabic_starters_has_english(client):
    for _, title, body in starters.available("ar"):
        lesson = client.post("/api/lessons", json={"text": body, "lang": "ar"}).json()["id"]
        out = client.get(f"/api/lessons/{lesson}/translation").json()
        tokens = client.get(f"/api/lessons/{lesson}").json()["tokens"]
        assert set(out) == {str(t["sent_id"]) for t in tokens}, title


def test_only_the_maintainers_account_reaches_claude(client, monkeypatch):
    stub = StubTranslator()
    StubTranslator.calls = 0
    monkeypatch.setitem(translate._cache, ("ar", "en"), stub)
    lesson = client.post("/api/lessons", json={"text": "مَرْحَبا يا عالَم.", "lang": "ar"})
    assert client.get(f"/api/lessons/{lesson.json()['id']}/translation").status_code == 503
    assert StubTranslator.calls == 0


def test_your_own_arabic_text_is_translated_whole_and_kept(client, monkeypatch):
    stub = StubTranslator()
    StubTranslator.calls = 0
    monkeypatch.setitem(translate._cache, ("ar", "en"), stub)
    monkeypatch.setattr(lessons, "PAGE_TOKENS", 2)
    with connect() as conn:
        conn.execute("UPDATE user SET authelia_sub = 'maintainer'")
    text = "مَرْحَبا يا عالَم. كيف الحال؟ أَنا هون."
    lesson = client.post("/api/lessons", json={"text": text, "lang": "ar"}).json()["id"]
    for page in range(3):
        assert client.get(f"/api/lessons/{lesson}/translation?page={page}").json()
    assert StubTranslator.calls == 1


class StubExplainer:
    name = "stub"

    def __init__(self):
        self.asked = []

    def explain(self, sentence, words):
        self.asked.append((sentence, words))
        return [(f"meaning of {w}", "say") for w in words]


def arabic_lesson(client, monkeypatch, maintainer=True):
    stub = StubExplainer()
    monkeypatch.setitem(translate._cache, ("ar", "en"), stub)
    lesson = client.post(
        "/api/lessons", json={"text": "رحت عالسوق. رجعت عالبيت.", "lang": "ar"}
    ).json()["id"]
    if maintainer:
        with connect() as conn:
            conn.execute("UPDATE user SET authelia_sub = 'me' WHERE name = 'alice'")
    return lesson, stub


def test_a_tapped_word_explains_its_sentence_once(client, monkeypatch):
    lesson, stub = arabic_lesson(client, monkeypatch)
    first = client.get(f"/api/lessons/{lesson}/word?idx=1").json()
    assert first == {"meaning": "meaning of عالسوق", "say": "say"}
    # the rest of that sentence came with it
    assert client.get(f"/api/lessons/{lesson}/word?idx=0").json()["meaning"] == "meaning of رحت"
    assert len(stub.asked) == 1
    assert stub.asked[0][0] == "رحت عالسوق."


def test_only_the_maintainer_has_words_explained(client, monkeypatch):
    lesson, stub = arabic_lesson(client, monkeypatch, maintainer=False)
    assert client.get(f"/api/lessons/{lesson}/word?idx=0").json() is None
    assert stub.asked == []


def test_another_reader_cannot_ask_about_your_words(client, other, monkeypatch):
    lesson, stub = arabic_lesson(client, monkeypatch)
    assert other.get(f"/api/lessons/{lesson}/word?idx=0").status_code == 404
    assert stub.asked == []
