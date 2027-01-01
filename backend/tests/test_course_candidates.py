from ll_textreader.course_suggestions import candidate


def test_article():
    for prefix in ("", "ال", "وال", "بال", "عال", "لل"):
        word = prefix + "تلسكوب"
        assert candidate(word, word, "X", set()) == "تلسكوب"
        assert candidate(word, word, "X", {"تلسكوب"}) is None
    assert candidate("والتلسكوب", "والتلسكوب", "X", {"التلسكوب"}) is None


def test_conservative():
    for word in ("ولد", "والد", "باب", "اليد"):
        assert candidate(word, word, "X", set()) == word
    assert candidate("اليوم", "اليوم", "ADV", set()) == "اليوم"
    assert candidate("الكتاب", "كتاب", "NOUN", set()) == "كتاب"
    assert candidate("سامي", "سامي", "PROPN", set()) is None
    assert candidate("abc", "abc", "X", set()) is None
