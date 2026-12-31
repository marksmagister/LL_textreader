import json
import runpy
from pathlib import Path

import pytest

from ll_textreader import db
from ll_textreader.config import settings

from .conftest import user_id

script = runpy.run_path(str(Path(__file__).parents[2] / "scripts/import-course-words.py"))
sync = script["sync"]
A, B, C = "ظظف", "غغف", "ضضف"


def test_answers(tmp_path):
    words = [dict(id=i, ar=w, topic="nouns") for i, w in zip("abc", [A, B, C], strict=True)]
    words.append(dict(id="d", ar=B + "ة", topic="nouns", formOf="b"))
    tokens = [dict(ar=w["ar"], w=w["id"]) for w in words]
    (tmp_path / "words.json").write_text(json.dumps(dict(words=words)))
    (tmp_path / "sentences.json").write_text(
        json.dumps(dict(sentences=[dict(id="s", tokens=tokens)]))
    )
    events = [dict(type=t, item="w:c", words=["c"]) for t in ("shown", "skip", "reveal", "rate")]
    events += [
        dict(type="sentence", uid="old", item="w:c"),
        dict(
            type="sentence",
            uid="new",
            replaces="old",
            item="s",
            target="a",
            words=["a", "c", "d"],
            hard=["d"],
        ),
    ]
    expected = {(A, "NOUN"), (B, "NOUN")}
    assert script["answered"](tmp_path, events) == expected
    assert script["answered"](tmp_path, [dict(type="sentence", item="s")]) == expected | {
        (C, "NOUN")
    }
    assert script["answered"](tmp_path, [dict(type="sentence", item="w:d")]) == {(B, "NOUN")}


def lesson(uid):
    with db.connect() as conn:
        lid = conn.execute(
            "INSERT INTO lesson(user_id,lang,title,body,pipeline_id) "
            "VALUES (?,'ar','test',?,'test')",
            (uid, A),
        ).lastrowid
        conn.execute(
            "INSERT INTO token(lesson_id,idx,surface,norm,lemma,pos,char_start,char_end,sent_id)"
            " VALUES (?,0,?,?,?,'X',0,3,0)",
            (lid, A, A, A),
        )
        return lid


def test_sync(client, other):
    uid = user_id()
    lesson(uid)
    db.init_db()
    keys = {(w, "X") for w in (A, B, C)}
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO lemma_status(user_id,lang,lemma,pos,status) VALUES (?,'ar',?,'X',0)",
            (uid, C),
        )
    with db.connect() as conn:
        assert sync(conn, uid, keys, dry_run=True)[1] == 2
    with db.connect() as conn:
        batch, n = sync(conn, uid, keys)
        assert n == 2
        assert conn.execute("SELECT n_learning FROM lesson").fetchone()[0] == 1
        assert not conn.execute("SELECT * FROM exposure").fetchall()
    assert client.get("/api/vocab?lang=ar").json()["by_status"]["learning"] == 2
    assert other.get("/api/vocab?lang=ar").json()["total"] == 0
    with db.connect() as conn:
        assert sync(conn, uid, keys)[1] == 0
        conn.execute("UPDATE lemma_status SET note='edit' WHERE lemma=?", (B,))
    with db.connect() as conn:
        assert sync(conn, uid, set(), batch)[1] == 1
        assert dict(conn.execute("SELECT lemma,status FROM lemma_status")) == {B: 1, C: 0}
        assert conn.execute("SELECT n_learning FROM lesson").fetchone()[0] == 0


def test_suggestions(client, other, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    url = "/api/terms/suggestions"
    params = dict(lesson_id=lesson(user_id()), idx=0)
    assert client.get(url).json() is None
    client.post(url, params=params)
    path = tmp_path / "ar-course.json"
    empty = dict(rows=[], clips={})
    path.write_text(json.dumps(empty))
    assert client.get(url).json() == []
    for c in [client, client, other]:
        assert c.post(url, params=params).status_code == 204
    assert client.get(url).json() == [A]
    assert other.get(url).json() == []
    path.write_text(json.dumps(dict(**empty, forms=[A])))
    assert client.get(url).json() == []
    path.write_text(json.dumps(empty))
    client.delete(url, params=dict(word=A))
    client.post(url, params=params)
    assert client.get(url).json() == []
    assert client.get("/api/vocab?lang=ar").json()["total"] == 0


def test_russian(client, tmp_path):
    pytest.importorskip("ru_core_news_md")
    (tmp_path / "course.json").write_text('{"lang":"ru"}')
    tokens = [dict(ar="Я"), dict(ar="прочитала", w="read"), dict(ar="книгу.", w="book")]
    (tmp_path / "sentences.json").write_text(
        json.dumps(dict(sentences=[dict(id="s", tokens=tokens)]))
    )
    lang = script["course_lang"](tmp_path)
    events = [dict(type="sentence", item="s", words=["book"])]
    keys = script["answered"](tmp_path, events, lang)
    assert keys == {("книга", "NOUN")}
    uid = user_id()
    with db.connect() as conn:
        sync(conn, uid, keys)
    with db.connect() as conn:
        assert sync(conn, uid, keys, dry_run=True, lang=lang)[1] == 1
    with db.connect() as conn:
        batch, n = sync(conn, uid, keys | {("читать", "VERB")}, lang=lang)
        assert n == 2
        conn.execute("UPDATE lemma_status SET status=5 WHERE lemma='читать'")
    with db.connect() as conn:
        assert sync(conn, uid, keys | {("читать", "VERB")}, lang=lang)[1] == 0
    with db.connect() as conn:
        assert sync(conn, uid, set(), batch)[1] == 1
        assert dict(conn.execute("SELECT lang,status FROM lemma_status")) == {"ar": 1, "ru": 5}


def test_practise(client, monkeypatch):
    path = "/api/account/practise"
    monkeypatch.setattr(settings, "practise", "")
    assert client.get(path).json() == {}
    url = "https://example.invalid/?key=private"
    monkeypatch.setattr(settings, "practise", f"ru={url},ar=javascript:bad,fr=//bad,it=http://[")
    assert client.get(path).json() == {"ru": url}
    client.cookies.clear()
    assert client.get(path).status_code == 401
    for public in ("/api/auth/me", "/api/health"):
        assert url not in client.get(public).text

