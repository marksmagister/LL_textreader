import json
import runpy
from pathlib import Path

from ll_textreader.config import settings
from ll_textreader.nlp import languages
from ll_textreader.nlp.languages import ar


def test_course(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    before = ar.adapter().pipeline_id
    script = Path(__file__).parents[2] / "scripts/import-course-words.py"
    build = runpy.run_path(str(script))["build"]
    audio = tmp_path / "audio/words"
    audio.mkdir(parents=True)
    words = []
    for name, text in [
        ("home", "بيت"),
        ("verb", "كتب – يكتب"),
        ("food", "أَكل"),
        ("eat", "أكِل"),
        ("phrase", "صباح الخير"),
        ("missing", "قمر"),
    ]:
        words.append(dict(id=name, ar=text, tr=name, en=name, topic="nouns"))
        if name != "missing":
            (audio / f"{name}.mp3").write_bytes(name.encode())
    tokens = [
        dict(ar="بيتها؟", w="home"),
        dict(ar="كتب", w="home"),
        dict(ar="كليها", w="eat"),
        dict(ar="كليها", w="food"),
        dict(ar="صباح", w="phrase"),
    ]
    (tmp_path / "words.json").write_text(json.dumps(dict(words=words)))
    (tmp_path / "sentences.json").write_text(json.dumps(dict(sentences=[dict(tokens=tokens)])))
    data = build(tmp_path)
    assert data == build(tmp_path)
    (tmp_path / "ar-course.json").write_text(json.dumps(data))
    adapter = ar.adapter()
    monkeypatch.setitem(languages._cache, "ar", adapter)
    assert before != adapter.pipeline_id
    assert adapter.forms["بيتها"] == ("بيت", "NOUN")
    assert "كليها" not in adapter.forms and "أكل" not in adapter.forms
    ar.load_glosses()
    assert client.get("/api/dictionary?lang=ar&lemma=قمر").json()[0]["gloss"] == "missing: missing"
    for form in ["كتب", "يَكتب"]:
        assert client.get("/api/dictionary/ar/audio", params=dict(surface=form)).content == b"verb"
    for form in ["بيتها", "عالبيت"]:
        assert client.get("/api/dictionary/ar/clip", params=dict(surface=form)).json() == {
            "spoken": "بيت"
        }
    for form in ["صباح", "قمر", "أكل", "كليها", "وبيت"]:
        assert client.get("/api/dictionary/ar/clip", params=dict(surface=form)).json() is None
        assert client.get("/api/dictionary/ar/audio", params=dict(surface=form)).status_code == 404
