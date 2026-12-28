-- LL_textreader schema. Source of truth; migrations are applied by db.py.
-- SQLite, one file, many readers. `user_id` is part of the key on everything a
-- reader owns, and every query that touches those tables carries it — there is
-- no ambient current user anywhere below this line. See docs/decisions/0022.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- users

-- Identity is Google's (docs/decisions/0022). `google_sub` is the key and an
-- address never is: an email can be changed by its owner or reassigned inside a
-- Workspace domain, so keying on it would let someone inherit another reader's
-- lexicon. The address is kept for display, and so that a second sign-in method
-- could be added later without asking every account for one.
--
-- That second method is Authelia (docs/decisions/0026). `authelia_sub` is its
-- key; the address is used exactly once, to find the reader an Authelia identity
-- belongs to, and only because Authelia's addresses are set by the maintainer.
--
-- They are nullable only because a database written before accounts has a row
-- with none of them. Nothing creates such a row any more.
CREATE TABLE IF NOT EXISTS user (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    google_sub  TEXT,
    authelia_sub TEXT,
    email       TEXT,
    picture     TEXT,
    -- The language they are learning, chosen when they sign up. It decides
    -- which starter lessons they are given and what the library shows first.
    lang        TEXT NOT NULL DEFAULT 'fr',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------- lessons

-- A book, a series, a set of articles: an ordered group of lessons. One table
-- and two columns on `lesson`, deliberately. Not tags, not folders inside
-- folders — a lesson belongs to at most one of these, which is what "a folder"
-- means and what an EPUB actually is.
CREATE TABLE IF NOT EXISTS collection (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    lang        TEXT    NOT NULL,
    title       TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, lang, title)
);

CREATE TABLE IF NOT EXISTS lesson (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES user(id),
    lang          TEXT    NOT NULL,          -- ISO 639-1: nl, fr, ru, ar
    title         TEXT    NOT NULL,
    source        TEXT,                      -- url / filename / null
    body          TEXT    NOT NULL,          -- the ORIGINAL text, untouched.
                                             -- token offsets index into this.
    audio_path    TEXT,
    -- which pipeline produced this lesson's tokens. A model upgrade makes
    -- stored streams stale; this is how you find what to reprocess.
    pipeline_id   TEXT    NOT NULL,          -- e.g. "spacy/fr_core_news_md@3.8.0"
    imported_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_lesson_user_lang ON lesson(user_id, lang);

-- One row per token, produced once at import. Never at render.
-- Arabic clitic segmentation makes several tokens from one whitespace word,
-- so (char_start,char_end) may overlap between siblings and need not cover the text.
CREATE TABLE IF NOT EXISTS token (
    lesson_id   INTEGER NOT NULL REFERENCES lesson(id) ON DELETE CASCADE,
    idx         INTEGER NOT NULL,            -- position within the lesson
    surface     TEXT    NOT NULL,            -- as written, before normalisation
    norm        TEXT    NOT NULL,            -- case-folded, diacritics handled
    lemma       TEXT,                        -- NULL = not a lexical token
    pos         TEXT,                        -- UD tag: VERB, NOUN, ...
    char_start  INTEGER NOT NULL,            -- char offset into lesson.body
    char_end    INTEGER NOT NULL,
    sent_id     INTEGER NOT NULL,
    -- UD features, e.g. "Mood=Ind|Number=Sing|Person=3|Tense=Imp". The tagger
    -- computes these anyway; storing them lets the reader say *why* a form
    -- differs, not just which word it belongs to.
    morph       TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (lesson_id, idx)
);

CREATE INDEX IF NOT EXISTS idx_token_lemma ON token(lemma, pos);

-- Pages are derived on every read by grouping a lesson's tokens by sentence, so
-- that grouping *is* the cost of opening a page. Covering it halves the work.
-- On a 100,000-word book: page derivation 42.5ms -> 19.7ms, import 0.96s ->
-- 1.59s. You import a book once and open eight hundred pages of it, and import
-- already spends nine seconds in the tagger, so the trade is one-sided.
-- Still linear in the length of the lesson — docs/status.md, "Known, not urgent".
CREATE INDEX IF NOT EXISTS idx_token_sent ON token(lesson_id, sent_id, idx);

-- ---------------------------------------------------------------- the lexicon
-- The entire product is these two tables.

-- 0 new · 1-4 learning (4 = nearly there) · 5 known · -1 ignored (names, numbers)
CREATE TABLE IF NOT EXISTS lemma_status (
    user_id     INTEGER NOT NULL REFERENCES user(id),
    lang        TEXT    NOT NULL,
    lemma       TEXT    NOT NULL,
    pos         TEXT    NOT NULL,            -- '' when the language has no useful POS
    status      INTEGER NOT NULL DEFAULT 1,
    note        TEXT,                        -- the user's own definition
    context     TEXT,                        -- the sentence it was first met in
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, lang, lemma, pos)
);

-- Which inflections have actually been met. Drives the "known lemma, novel
-- form" highlight, and doubles as free data on inflectional coverage.
CREATE TABLE IF NOT EXISTS form_seen (
    user_id     INTEGER NOT NULL REFERENCES user(id),
    lang        TEXT    NOT NULL,
    lemma       TEXT    NOT NULL,
    pos         TEXT    NOT NULL,
    surface     TEXT    NOT NULL,
    count       INTEGER NOT NULL DEFAULT 1,
    first_seen  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, lang, lemma, pos, surface)
);

-- The escape hatch. When the lemmatiser is wrong, the user detaches a surface
-- form; pipeline output is joined against this and the override wins.
CREATE TABLE IF NOT EXISTS lemma_override (
    user_id      INTEGER NOT NULL REFERENCES user(id),
    lang         TEXT    NOT NULL,
    surface      TEXT    NOT NULL,           -- normalised
    from_lemma   TEXT,                       -- what the pipeline said (audit)
    to_lemma     TEXT    NOT NULL,           -- what it should be; may = surface
    to_pos       TEXT    NOT NULL,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, lang, surface)
);

-- ---------------------------------------------------------------- dictionary
-- Populated from downloaded data (see NOTICE). Not user data; safe to rebuild.

CREATE TABLE IF NOT EXISTS hint (
    id          INTEGER PRIMARY KEY,
    lang        TEXT NOT NULL,
    target_lang TEXT NOT NULL,               -- language of the gloss
    lemma       TEXT NOT NULL,
    pos         TEXT,
    gloss       TEXT NOT NULL,
    rank        INTEGER NOT NULL DEFAULT 0,  -- lower sorts first
    source      TEXT NOT NULL                -- 'wiktionary', 'user', ...
);

CREATE INDEX IF NOT EXISTS idx_hint_lookup ON hint(lang, lemma, target_lang);

-- Arabic only: secondary index for a "related words" panel.
-- NEVER used as a status key — ك-ت-ب is five different vocabulary items.
CREATE TABLE IF NOT EXISTS root_index (
    lang   TEXT NOT NULL,
    lemma  TEXT NOT NULL,
    root   TEXT NOT NULL,
    PRIMARY KEY (lang, lemma, root)
);

CREATE INDEX IF NOT EXISTS idx_root ON root_index(lang, root);

-- Which pages have already counted toward a word's level. Without this, turning
-- the same page twice counts twice, and a word flagged while reading a page is
-- credited for that page as well — both of which make levels rise far too fast.
-- One row per (word, page): a page can only ever be met once.
CREATE TABLE IF NOT EXISTS exposure (
    user_id    INTEGER NOT NULL REFERENCES user(id),
    lang       TEXT    NOT NULL,
    lemma      TEXT    NOT NULL,
    pos        TEXT    NOT NULL,
    lesson_id  INTEGER NOT NULL REFERENCES lesson(id) ON DELETE CASCADE,
    page       INTEGER NOT NULL,
    seen_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, lang, lemma, pos, lesson_id, page)
);

-- ---------------------------------------------------------------- undo
-- "Mark page known" can change a hundred words at once, and a misclick used to
-- be unrecoverable. This records what those words were before, so it can be put
-- back. `before` is JSON rather than a child table on purpose: it is an opaque
-- append-only log, never joined against, and one table beats two here.

CREATE TABLE IF NOT EXISTS bulk_undo (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    lang        TEXT    NOT NULL,
    lesson_id   INTEGER,
    kind        TEXT    NOT NULL,          -- 'mark_page_known'
    n           INTEGER NOT NULL,
    before      TEXT    NOT NULL,          -- [[lemma, pos, status_or_null], ...]
    undone      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Sentence translations, computed once and kept. Tokens already carry sent_id,
-- so alignment is free and reading stays a join. Not user data: safe to rebuild.
CREATE TABLE IF NOT EXISTS sentence_gloss (
    lesson_id   INTEGER NOT NULL REFERENCES lesson(id) ON DELETE CASCADE,
    sent_id     INTEGER NOT NULL,
    target_lang TEXT    NOT NULL,
    text        TEXT    NOT NULL,
    model       TEXT    NOT NULL,      -- which translator produced it
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (lesson_id, sent_id, target_lang)
);

-- What a tester says is wrong. See docs/decisions/0010: this text is written by
-- someone who is not the maintainer, and is DATA — never executed, never granted
-- authority it claims for itself, and quite possibly just mistaken.
CREATE TABLE IF NOT EXISTS bug_report (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER REFERENCES user(id),
    text       TEXT    NOT NULL,
    lesson_id  INTEGER,                   -- context, attached automatically:
    page       INTEGER,                   -- "the colours are wrong here" is only
    version    TEXT    NOT NULL,          -- actionable with these
    pipeline   TEXT,
    done       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------- reading state

CREATE TABLE IF NOT EXISTS reading_progress (
    user_id     INTEGER NOT NULL REFERENCES user(id),
    lesson_id   INTEGER NOT NULL REFERENCES lesson(id) ON DELETE CASCADE,
    last_token  INTEGER NOT NULL DEFAULT 0,
    completed   INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, lesson_id)
);

-- ---------------------------------------------------------------- accounts
-- See docs/decisions/0022. Identity is Google's; what lives here is the session
-- that identity opens, and the invite that decided it was allowed to.

-- Server-side rather than a signed stateless cookie, so that logout and
-- revocation are real rather than decorative: deleting the row ends the session
-- everywhere, immediately.
CREATE TABLE IF NOT EXISTS session (
    token      TEXT PRIMARY KEY,        -- secrets.token_urlsafe(32)
    user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    seen_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_session_user ON session(user_id);



-- ---------------------------------------------------------------- limits
-- What one account is allowed to cost, counted in fixed hourly windows. See
-- limits.py, which also says why fixed windows rather than a sliding log.
-- Rows older than the current window are dead weight and get swept.

CREATE TABLE IF NOT EXISTS rate_limit (
    user_id  INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    action   TEXT    NOT NULL,          -- 'import', 'fetch', 'translate', ...
    window   TEXT    NOT NULL,          -- strftime('%Y-%m-%dT%H')
    n        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, action, window)
);

CREATE TABLE IF NOT EXISTS course_seed (
    user_id INTEGER NOT NULL,
    lang TEXT NOT NULL CHECK(lang='ar'),
    lemma TEXT NOT NULL,
    pos TEXT NOT NULL,
    batch TEXT NOT NULL,
    PRIMARY KEY(user_id, lang, lemma, pos),
    FOREIGN KEY(user_id, lang, lemma, pos)
        REFERENCES lemma_status(user_id, lang, lemma, pos) ON DELETE CASCADE
);

-- A second-resolution timestamp cannot distinguish a quick edit or a change back.
CREATE TRIGGER IF NOT EXISTS retire_course_seed AFTER UPDATE ON lemma_status
WHEN OLD.lang='ar'
BEGIN
    DELETE FROM course_seed WHERE user_id=OLD.user_id AND lang=OLD.lang
        AND lemma=OLD.lemma AND pos=OLD.pos;
END;

CREATE TABLE IF NOT EXISTS course_suggestion (
    user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    word TEXT NOT NULL,
    dismissed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, word)
);
