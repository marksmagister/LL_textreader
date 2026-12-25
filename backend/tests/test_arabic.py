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
