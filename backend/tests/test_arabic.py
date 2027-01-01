from ll_textreader.db import connect
from ll_textreader.importers.plain_text import reprocess
from ll_textreader.nlp.languages import get_adapter
from ll_textreader.starters import available


def test_every_starter_word_is_listed():
    ar = get_adapter("ar")
    assert len(available("ar")) == 7
    missing = {t.surface for *_, body in available("ar") for t in ar.analyse(body) if t.pos == "X"}
    assert not missing


def test_offsets_marks_and_unlisted_words():
    text = "عَالبيت! عالبيت قمر."
    tokens = get_adapter("ar").analyse(text)
    assert all(text[t.char_start : t.char_end] == t.surface for t in tokens)
    vowelled, _, plain, unknown, _ = tokens
    assert (vowelled.norm, vowelled.lemma) == (plain.norm, plain.lemma) == ("عالبيت", "بيت")
    assert (unknown.lemma, unknown.pos) == ("قمر", "X")
    assert [t.sent_id for t in tokens] == [0, 0, 1, 1, 1]


def test_and_and_the_belong_to_the_listed_word():
    def read(word):
        t = get_adapter("ar").analyse(word)[0]
        return t.lemma, t.pos

    office = read("مكتب")
    assert office[1] == "NOUN"
    for form in ["المكتب", "والمكتب", "عالمكتب", "للمكتب", "بالمكتب", "ومكتب"]:
        assert read(form) == office, form
    # an unlisted word stays its own, and so do words that only look prefixed
    for form in ["القمر", "الما", "ولا", "ورا"]:
        assert read(form)[0] not in {office[0], "ما", "لا"}, form


def test_reprocessing_keeps_marks_made_on_the_whole_word(client, monkeypatch):
    ar = get_adapter("ar")
    with monkeypatch.context() as old:
        old.setattr(ar, "lookup", lambda norm: ar.forms.get(norm, (norm, "X")))
        old.setattr(ar, "pipeline_id", "old")
        lesson = client.post("/api/lessons", json={"text": "والمكتب.", "lang": "ar"}).json()["id"]
        mark = {"lang": "ar", "lemma": "والمكتب", "pos": "X", "status": 5, "surface": "والمكتب"}
        client.put("/api/terms", json=mark)
    with connect() as conn:
        assert reprocess(conn, lesson)
    assert client.get(f"/api/lessons/{lesson}").json()["tokens"][0]["state"] == "known"
