"""Install Arabic course data or seed Arabic and Russian answers."""

import argparse
import json
import re
import shutil
import uuid
from collections import defaultdict
from pathlib import Path

from ll_textreader.config import settings
from ll_textreader.counts import refresh_for_words
from ll_textreader.db import connect, init_db
from ll_textreader.importers.plain_text import reprocess
from ll_textreader.nlp.languages import ar, get_adapter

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


def catalogue(course):
    words = {w["id"]: w for w in json.loads((course / "words.json").read_text())["words"]}
    sentences = json.loads((course / "sentences.json").read_text())["sentences"]
    hand = {ar.bare(f): (lemma, p) for f, lemma, p, _ in ar.hand_rows()}
    lemmas = {lemma: p for lemma, p in hand.values()}
    direct = defaultdict(set)
    candidates = defaultdict(set)
    keys = {}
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

    return words, sentences, keys, direct, candidates, hand


def build(course):
    words, _, keys, direct, candidates, hand = catalogue(course)
    audio = settings.data_dir / "ar-audio"
    audio.mkdir(parents=True, exist_ok=True)
    copied = set()
    for id_ in keys:
        src = course / "audio" / "words" / f"{id_}.mp3"
        if src.is_file() and src.stat().st_size:
            shutil.copyfile(src, audio / src.name)
            copied.add(id_)
        else:
            print("missing clip", id_)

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
    forms = {f for f, ids in candidates.items() if ids}
    forms.update(ar.bare(lemma) for lemma, _ in keys.values())
    return dict(rows=rows, clips=clips, forms=sorted(forms))


def install(course):
    data = build(course)
    path = settings.data_dir / "ar-course.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)
    print(ar.load_glosses(), "Arabic glosses")
    with connect() as conn:
        for row in conn.execute("SELECT id FROM lesson WHERE lang='ar'").fetchall():
            if reprocess(conn, row["id"]):
                print("reprocessed lesson", row["id"])


def course_lang(course):
    path = course / "course.json"
    return json.loads(path.read_text()).get("lang", "ar") if path.exists() else "ar"


def russian_keys(sentences, ids):
    adapter = get_adapter("ru")
    keys = set()
    for sentence in sentences:
        tokens = sentence["tokens"]
        start = 0
        spans = []
        for token in tokens:
            end = start + len(token["ar"])
            if token.get("w") in ids:
                spans.append((start, end))
            start = end + 1
        if spans:
            for t in adapter.analyse(" ".join(token["ar"] for token in tokens)):
                if t.lemma and any(a <= t.char_start and t.char_end <= b for a, b in spans):
                    keys.add((t.lemma, t.pos))
    return keys


def answered(course, events, lang="ar"):
    if lang == "ru":
        sentences = json.loads((course / "sentences.json").read_text())["sentences"]
    else:
        _, sentences, keys, *_ = catalogue(course)
    items = {s["id"]: {t.get("w") for t in s["tokens"]} for s in sentences}
    # vocab.js activeEvents: only the winning terminal regrade of each chain.
    grades = [e for e in events if e["type"] == "sentence"]
    parents = {e["uid"]: e["replaces"] for e in grades if e.get("replaces")}
    replaced = set(parents.values())
    winners = {}
    for i, e in enumerate(grades):
        if e.get("uid") in replaced:
            continue
        root = e.get("uid", i)
        seen = set()
        while root in parents and root not in seen:
            seen.add(root)
            root = parents[root]
        rank = (e.get("t", 0), e.get("uid", ""))
        if root not in winners or rank > winners[root][0]:
            winners[root] = rank, e

    ids = set()
    for _, e in winners.values():
        item = e.get("item", "")
        # Logged words exclude skipped items. Resolve old item-only records.
        words = (
            set(e["words"])
            if "words" in e
            else ({item[2:]} if item.startswith("w:") else items.get(item, set()))
        )
        if e.get("target"):
            words &= {e["target"], *e.get("missed", []), *e.get("hard", [])}
        ids.update(words)
    if lang == "ru":
        return russian_keys(sentences, ids - {None})
    return {keys[w] for w in ids if w in keys}


def sync(conn, user, words, undo=None, dry_run=False, lang="ar"):
    conn.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
    if not conn.execute("SELECT 1 FROM user WHERE id=?", (user,)).fetchone():
        raise ValueError("No such reader user")
    batch = undo or uuid.uuid4().hex
    changed = []
    if undo:
        # Undo takes no course directory. Each batch belongs to one language.
        row = conn.execute(
            "SELECT lang FROM course_seed WHERE user_id=? AND batch=?", (user, batch)
        ).fetchone()
        if not row:
            return batch, 0
        lang = row[0]
        changed = [
            tuple(r)
            for r in conn.execute(
                "SELECT lemma,pos FROM course_seed WHERE user_id=? AND batch=?", (user, batch)
            )
        ]
        if dry_run:
            return batch, len(changed)
        conn.executemany(
            "DELETE FROM lemma_status WHERE user_id=? AND lang=? AND lemma=? AND pos=?",
            [(user, lang, *key) for key in changed],
        )
    else:
        if dry_run:
            existing = {
                tuple(r)
                for r in conn.execute(
                    "SELECT lemma,pos FROM lemma_status WHERE user_id=? AND lang=?", (user, lang)
                )
            }
            return batch, len(words - existing)
        for key in sorted(words):
            if conn.execute(
                "INSERT INTO lemma_status(user_id,lang,lemma,pos,status) "
                "VALUES (?,?,?,?,1) ON CONFLICT DO NOTHING",
                (user, lang, *key),
            ).rowcount:
                conn.execute(
                    "INSERT INTO course_seed VALUES (?,?,?,?,?)", (user, lang, *key, batch)
                )
                changed.append(key)
    refresh_for_words(conn, user, lang, changed)
    return batch, len(changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("course", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--events", type=Path)
    mode.add_argument("--undo", metavar="BATCH")
    parser.add_argument("--user", type=int)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.undo and not args.course:
        parser.error("course directory required")
    lang = "ar" if args.undo else course_lang(args.course)
    if lang not in ("ar", "ru"):
        parser.error("unsupported course language")
    if lang == "ru" and not args.events:
        parser.error("Russian requires --events and --user")
    if args.events or args.undo:
        if args.user is None:
            parser.error("--user ID required")
        words = set()
        if args.events:
            with args.events.open() as log:
                words = answered(
                    args.course, (json.loads(line) for line in log if line.strip()), lang
                )
        if not args.dry_run:
            init_db()
        with connect() as conn:
            batch, count = sync(conn, args.user, words, args.undo, args.dry_run, lang)
        print("Dry run" if args.dry_run else "Applied", "remove" if args.undo else "add", count)
        if count and not args.dry_run and not args.undo:
            print("Undo with --user", args.user, "--undo", batch)
    elif args.dry_run or args.user is not None:
        parser.error("supply --events or --undo")
    else:
        install(args.course)
