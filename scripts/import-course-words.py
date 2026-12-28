"""Install the private Arabic course into the reader's data directory."""

import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from ll_textreader.config import settings
from ll_textreader.db import connect
from ll_textreader.importers.plain_text import reprocess
from ll_textreader.nlp.languages import ar

TOPIC = dict(
    verbs="VERB",
    nouns="NOUN",
    adj="ADJ",
    num="NUM",
    pron="PRON",
    people="NOUN",
    food="NOUN",
    days="NOUN",
)
POS = {
    key: pos
    for pos, keys in {
        "INTJ": "marhaba shukran afwan aiwa",
        "NOUN": "ismu umr sane yom usbu3 marrat marra marrtein duhur subih "
        "masa2 saa3a rubi3 tilit nuss ishi janoob",
        "ADJ": "mnih asif sakin jay taani falastini almani inglizi arabi fransi italy seeni",
        "ADV": "keef ba3dein alyom bukra imbarih adatan dayman abadan bizzabt "
        "wein kaman kteer hon hunak lesh qaddeish",
        "ADP": "ba3d min fi ma3 bidun bala ala",
        "PRON": "shu hada",
        "DET": "kul ayy",
        "NUM": "kam",
        "PART": "mish ma la illa",
        "CCONJ": "w bas",
        "PROPN": "falastin nablus ramallah quds almanya",
    }.items()
    for key in keys.split()
}


def build(course):
    words = {w["id"]: w for w in json.loads((course / "words.json").read_text())["words"]}
    sentences = json.loads((course / "sentences.json").read_text())["sentences"]
    hand = {ar.bare(f): (lemma, p) for f, lemma, p, _ in ar.hand_rows()}
    lemmas = {lemma: p for lemma, p in hand.values()}
    direct = defaultdict(set)
    candidates = defaultdict(set)
    keys = {}
    audio = settings.data_dir / "ar-audio"
    audio.mkdir(parents=True, exist_ok=True)
    copied = set()
    for id_, w in words.items():
        halves = re.split(r"\s*–\s*", w["ar"])
        if not all(ar.bare(h).isalpha() for h in halves):
            print("skip phrase", id_, w["ar"])
            continue
        for h in halves:
            direct[ar.bare(h)].add(id_)
            candidates[ar.bare(h)].add(id_)
        pos = TOPIC.get(w["topic"], POS.get(id_, "X"))
        lemma = halves[0]
        for h in halves:
            if ar.bare(h) in hand:
                lemma, pos = hand[ar.bare(h)]
                break
            if h in lemmas:
                lemma, pos = h, lemmas[h]
                break
        keys[id_] = lemma, pos
        if pos == "X":
            print("unknown POS", id_)
        if not re.fullmatch(r"[\w-]+", id_):
            raise ValueError(id_)
        src = course / "audio" / "words" / f"{id_}.mp3"
        if src.is_file() and src.stat().st_size:
            shutil.copyfile(src, audio / src.name)
            copied.add(id_)
        else:
            print("missing clip", id_)

    for id_, (_, pos) in keys.items():
        parent = words[id_].get("formOf")
        if (
            parent in keys
            and pos in ("NOUN", "ADJ")
            and keys[parent][1] == pos
            and ar.bare(words[id_]["ar"]).endswith("ة")
        ):
            keys[id_] = keys[parent]
    for s in sentences:
        for t in s["tokens"]:
            if not t.get("w"):
                continue
            form = re.sub(r"^[^\w]+|[^\w]+$", "", ar.bare(t["ar"]))
            if t["w"] in keys and form.isalpha():
                candidates[form].add(t["w"])
            else:
                print("skip token", t["w"], t["ar"])
    for f, (lemma, _) in hand.items():
        candidates[f].update(direct.get(ar.bare(lemma), ()))

    rows, clips = [], {}
    listed = set()
    glossed = {(lemma, p) for _, lemma, p, g in ar.hand_rows() if g}
    for f, ids in sorted(candidates.items()):
        if not ids:
            continue
        if len(ids) == 1:
            (id_,) = ids
            listed.add(id_)
            if f not in hand:
                lemma, pos = keys[id_]
                w = words[id_]
                gloss = "" if (lemma, pos) in glossed else f"{w['tr']}: {w['en']}"
                rows.append([f, lemma, pos, gloss])
                glossed.add((lemma, pos))
        else:
            print("ambiguous", f, *sorted(ids))
        matches = direct.get(f) or ids
        if len(matches) == 1:
            (id_,) = matches
            if id_ in copied:
                clips[f] = [id_, "" if f in direct else words[id_]["ar"]]
    print(
        f"{len(words)} entries: {len(listed)} with forms, "
        f"{sum(p != 'X' for _, p in keys.values())} with POS, {len(copied)} clips copied, "
        f"{len(set(c[0] for c in clips.values()))} playable"
    )
    print("no unique form:", *sorted(keys.keys() - listed))
    return dict(rows=rows, clips=clips)


if __name__ == "__main__":
    data = build(Path(sys.argv[1]))
    path = settings.data_dir / "ar-course.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)
    print(ar.load_glosses(), "Arabic glosses")
    with connect() as conn:
        for row in conn.execute("SELECT id FROM lesson WHERE lang='ar'").fetchall():
            if reprocess(conn, row["id"]):
                print("reprocessed lesson", row["id"])
