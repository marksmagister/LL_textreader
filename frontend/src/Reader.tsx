import { useEffect, useRef, useState } from 'react'
import {
  clearOverride,
  define,
  finishPage,
  pronunciation,
  readLesson,
  setOverride,
  setTerm,
  translation,
  wordMeaning,
} from './api'
import { t, uiLocale } from './i18n'
import { describe, grammarLocale } from './morph'
import { nextAsking, nextSentence, segments, sentenceBounds, swipeAction } from './reading'
import StoryPlayer from './StoryPlayer'
import { speak, stop } from './speak'
import type { Gloss, LessonDetail, Token } from './types'

/** Spans over the original text. The slicing lives in reading.ts, where it can
 *  be tested; this only turns segments into elements. */
function render(
  lesson: LessonDetail,
  cursor: number,
  word: number | null = null,
  // The sentence to mark, when there are no word timings for it.
  sentence: number | null = null,
  from = 0,
  to = Infinity,
) {
  return segments(lesson, from, to).map((s, i) =>
    s.token ? (
      <span
        key={s.token.idx}
        data-i={s.at}
        data-speaking={s.token.idx === word || undefined}
        data-playing={s.token.sent_id === sentence || undefined}
        className={`tok tok--${s.token.state}${s.at === cursor ? ' tok--cursor' : ''}`}
      >
        {s.text}
      </span>
    ) : (
      <span key={`gap-${i}`}>
        {lesson.lang === 'ar'
          ? // A blank line at Arabic size is a hole in the page: keep the
            // paragraph break, make it short.
            s.text.split(/\n{2,}/).flatMap((part, j) =>
              j ? [<span key={j} className="para-gap" />, part] : [part])
          : s.text}
      </span>
    ),
  )
}

/** With translations on, the page is laid out sentence by sentence so each
 *  English line starts where its French does. */
function renderWithGlosses(
  lesson: LessonDetail,
  cursor: number,
  english: Record<string, string>,
  active: number | null,
  word: number | null,
) {
  return [...sentenceBounds(lesson).entries()].map(([sentId, [a, b]]) => (
    <p key={sentId} className={active === sentId && word === null ? 'sentence playing' : 'sentence'}>
      {render(lesson, cursor, word, null, a, b)}
      {english[sentId] && <span className="gloss-line" lang="en" dir="ltr">{english[sentId]}</span>}
    </p>
  ))
}

export default function Reader({
  id,
  onBack,
  onBulk,
  onPage,
}: {
  id: number
  onBack: () => void
  onBulk: (u: { id: number; n: number } | null) => void
  onPage: (page: number) => void
}) {
  const [lesson, setLesson] = useState<LessonDetail | null>(null)
  const [cursor, setCursor] = useState(-1)
  // null while the dictionary has not answered yet
  const [glosses, setGlosses] = useState<Gloss[] | null>(null)
  // An Arabic word the list lacks, explained in its sentence. '' = looking.
  const [meaning, setMeaning] = useState<{ meaning: string; say: string } | '' | null>(null)
  const [note, setNote] = useState('')
  const [english, setEnglish] = useState<Record<string, string> | null>(null)
  const [active, setActive] = useState<number | null>(null)
  const [word, setWord] = useState<number | null>(null)
  useEffect(() => {
    const target = text.current?.querySelector('[data-speaking], [data-playing], .playing')
    if (!target) return
    const box = target.getBoundingClientRect()
    const top = (document.querySelector('.story-player')?.clientHeight ?? 0) + 12
    const bottom = document.querySelector('.panel')?.getBoundingClientRect().top ?? window.innerHeight
    if (box.top < top || box.bottom > bottom - 12) {
      window.scrollBy(0, box.top - top - Math.max(0, (bottom - top - box.height) / 2))
    }
  }, [active, word, lesson?.page])
  const [englishError, setEnglishError] = useState('')
  // One sentence's English, shown in the panel without putting it all on the page.
  const [sentenceEnglish, setSentenceEnglish] = useState('')
  // Off by default: clicking a word to look at it and clicking to judge it are
  // different intentions, and conflating them silently would be worse than a
  // toggle. On, it turns a review pass into one click per word.
  const [markOnClick, setMarkOnClick] = useState(false)
  const [fixing, setFixing] = useState(false)
  const [fix, setFix] = useState('')
  const text = useRef<HTMLDivElement>(null)
  // Where a touch began, so a swipe can be told from a scroll (report #19).
  const swipe = useRef<{ x: number; y: number; t: number } | null>(null)
  const noteBox = useRef<HTMLInputElement>(null)
  const fixBox = useRef<HTMLInputElement>(null)
  // Whether the translator has been woken yet, so the wait can be explained.
  const firstTranslation = useRef(true)

  const request = useRef(0)
  const load = (page?: number) => {
    const current = ++request.current
    return readLesson(id, page).then((l) => {
      if (current !== request.current) return
      setLesson(l)
      setCursor(-1)
      setEnglish(null) // a new page has its own sentences
      // Arabic keeps English on from page to page: the whole text was asked for.
      if (english && l.lang === 'ar') void translation(id, l.page).then(
        (found) => current === request.current && setEnglish(found),
        () => {},
      )
      onPage(l.page) // so a bug report says which page you were looking at
      window.scrollTo(0, 0)
    })
  }

  useEffect(() => {
    load()
    return stop // don't carry on reading after you have left
  }, [id])

  // The lesson's own language, never the library's selector: opening a Russian
  // text while the library is set to Italian must still look words up in
  // Russian, mark them in the Russian lexicon and read them in a Russian voice.
  const lang = lesson?.lang ?? ''

  const token: Token | null = lesson && cursor >= 0 ? lesson.tokens[cursor] : null

  // Fetch the definition when the cursor lands on a word. The panel appears, but
  // focus stays in the text until you ask for it with Enter.
  useEffect(() => {
    setGlosses(null)
    setMeaning(null)
    if (!token?.lemma) return
    // The note you already wrote, not an empty box. It was being cleared here,
    // so a saved note was invisible the next time you opened the word and the
    // feature looked like it did nothing.
    setNote(token.note ?? '')
    setFixing(false)
    setFix('')
    let live = true
    define(lang, token.lemma, token.pos).then((g) => {
      if (!live) return
      setGlosses(g)
      if (g.length || lang !== 'ar') return
      setMeaning('')
      wordMeaning(id, token.idx).then(
        (found) => live && setMeaning(found),
        () => live && setMeaning(null),
      )
    })
    return () => {
      live = false
    }
  }, [id, lang, token?.idx, token?.lemma, token?.pos])

  useEffect(() => setSentenceEnglish(''), [lesson?.page, token?.sent_id])

  // Esc is handled at the window, not on the text container: after clicking a
  // panel button focus is in the panel, and the spec says Esc must always bring
  // you back to your place in the text. From a field it just returns focus; from
  // anywhere else it also closes the panel.
  useEffect(() => {
    const onEsc = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (document.querySelector('.scrim')) return // the palette owns Esc while open
      e.preventDefault()
      setFixing(false)
      if (!(e.target instanceof HTMLInputElement)) setCursor(-1)
      text.current?.focus()
    }
    window.addEventListener('keydown', onEsc)
    return () => window.removeEventListener('keydown', onEsc)
  }, [])

  // Tapping away is what Esc is on a phone, which has no Esc. Anywhere that is
  // neither a word nor the panel itself closes the panel — the same gesture the
  // palette, the report box and the account menu already answer to. Another word
  // is excluded because that is a move, not a dismissal.
  useEffect(() => {
    if (cursor < 0) return
    const away = (e: MouseEvent) => {
      const el = e.target as Element | null
      if (el?.closest?.('.panel') || el?.closest?.('[data-i]')) return
      setFixing(false)
      setCursor(-1)
    }
    document.addEventListener('mousedown', away)
    return () => document.removeEventListener('mousedown', away)
  }, [cursor])

  // Keep the word you are on in the part of the screen you can actually see.
  //
  // scrollIntoView({ block: 'center' }) centres in the viewport, and the panel
  // is fixed over the bottom of it — 60vh on a phone against 45vh here. Measured
  // at 375x800: centring put the word at 391px with the panel starting at 319px,
  // so every rating scrolled the next word to a spot 72px underneath the panel.
  // At 1280x800 the same word landed at 178px against a panel at 439px, which is
  // why this never showed up on a laptop.
  //
  // Centre it in what is left above the panel instead, and leave the page alone
  // when the word is already in that band: rating a word usually moves you a
  // word or two on, and animating a scroll that was not needed is motion the
  // reader did not ask for.
  useEffect(() => {
    if (cursor < 0) return
    const el = text.current?.querySelector(`[data-i="${cursor}"]`)
    if (!el) return
    const panel = document.querySelector('.panel')
    const floor = panel ? panel.getBoundingClientRect().top : window.innerHeight
    const box = el.getBoundingClientRect()
    const margin = 24
    if (box.top >= margin && box.bottom <= floor - margin) return
    window.scrollBy({ top: (box.top + box.bottom) / 2 - floor / 2, behavior: 'smooth' })
  }, [cursor])

  if (!lesson) return <main>…</main>

  // preventScroll because the effect above owns where the page sits. Focusing a
  // container this tall is a scroll the browser decides on, and it is not the
  // one we want.
  const toText = () => text.current?.focus({ preventScroll: true })

  /** Tab's whole job: never hunt for blue words. Wraps around the page. */
  const seek = (dir: 1 | -1) => setCursor(nextAsking(lesson.tokens, cursor, dir))

  const seekSentence = (dir: 1 | -1) => {
    const found = nextSentence(lesson.tokens, cursor, dir)
    if (found >= 0) setCursor(found)
  }

  /** The sentence the word sits in, so the lexicon remembers where you met it.
   *  Reconstructed from the body by offset, never from the tokens themselves. */
  const sentence = () => {
    if (!token || !lesson) return null
    const same = lesson.tokens.filter((t) => t.sent_id === token.sent_id)
    if (!same.length) return null
    const from = same[0].char_start - lesson.body_offset
    const to = same[same.length - 1].char_end - lesson.body_offset
    return lesson.body.slice(from, to).trim().slice(0, 300) || null
  }

  const save = async (status: number, at = cursor) => {
    const token = at >= 0 ? lesson.tokens[at] : null
    if (!token?.lemma) return null
    await setTerm({
      lang,
      lemma: token.lemma,
      pos: token.pos ?? '',
      status,
      surface: token.surface,
      note: note || null,
      context: sentence(),
      lesson_id: id,
      page: lesson.page,
    })
    const l = await readLesson(id, lesson.page)
    setLesson(l)
    setCursor(at)
    return l
  }

  const translateSentence = async () => {
    if (!token) return
    setSentenceEnglish(t('reader.translating'))
    try {
      const found = english ?? (await translation(id, lesson.page))
      setSentenceEnglish(found[token.sent_id] ?? t('reader.noTranslator'))
    } catch {
      setSentenceEnglish(t('reader.noTranslator'))
    }
  }

  /** Keep a note without touching the level. Writing a note about a word you
   *  have never judged means you are learning it; writing one about a word you
   *  have already rated should leave that rating alone. */
  const saveNote = async () => {
    if (!token?.lemma) return
    if (note.trim() === (token.note ?? '').trim()) return
    await save(token.status ?? 1)
  }

  /** Set a status, then jump straight to the next blue word. The core loop.
   *  Clicking a word rates that word rather than wherever the cursor was.
   *
   *  Seeks against the lesson the save handed back, not the one this closure
   *  captured: the word just rated usually appears again on the page, and the
   *  stale copy still had it blue, so Tab stopped on it a second time. */
  const rate = async (status: number, at = cursor) => {
    const fresh = await save(status, at)
    if (at === cursor) {
      setCursor(nextAsking((fresh ?? lesson).tokens, at, 1))
      toText()
    }
  }

  const reload = async () => {
    const keep = cursor
    setLesson(await readLesson(id, lesson.page))
    setCursor(keep)
  }

  /** "This is wrong." Blank detaches the form into its own entry, which is the
   *  common case — you don't want to retype the word, you want the reader to
   *  stop pretending it is something else. CLAUDE.md rule 5. */
  const saveOverride = async () => {
    if (!token?.lemma) return
    await setOverride({
      lang,
      surface: token.surface,
      from_lemma: token.lemma,
      to_lemma: fix.trim() || null,
      to_pos: fix.trim() ? (token.pos ?? 'X') : 'X',
    })
    setFixing(false)
    await reload()
    toText()
  }

  /** Turn the page: record what you've met, save your place, move on.
   *  On the last page there is nowhere to move on to, so finishing the lesson
   *  returns you to the library — otherwise the button silently does nothing. */
  const turn = async (markRestKnown: boolean, stay = false) => {
    const done = await finishPage(id, lesson.page, markRestKnown)
    // Handed upwards: finishing the last page leaves the reader, and the offer
    // to take it back has to outlive the screen that made it.
    onBulk(done.undo_id ? { id: done.undo_id, n: done.undo_n } : null)
    // Clearing a page is not the same as leaving it: you usually want to read it
    // through once more now that it is legible.
    if (stay) return load(lesson.page)
    if (lesson.page + 1 >= lesson.n_pages) return onBack()
    await load(lesson.page + 1)
  }

  const onKey = (e: React.KeyboardEvent) => {
    const typing = e.target instanceof HTMLInputElement
    if (typing) {
      // Only two keys reach through the note box; everything else is text.
      if (e.key === 'Enter' && e.currentTarget === fixBox.current)
        return (e.preventDefault(), saveOverride())
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) return (e.preventDefault(), rate(1))
      return
    }
    const k = e.key
    if (k === 'Tab') return (e.preventDefault(), seek(e.shiftKey ? -1 : 1))
    if (k === 'Enter') return (e.preventDefault(), noteBox.current?.focus())
    if (k === ' ') {
      // Space reads the sentence you are on. Shift-Space re-reads it, which is
      // the same call — cancel-then-speak means pressing again starts over.
      e.preventDefault()
      const text = sentence()
      return void (text ? speak(text, lang) : stop())
    }
    if (k === 'ArrowDown' || k === 'j') return (e.preventDefault(), seekSentence(1))
    if (k === 'ArrowUp') return (e.preventDefault(), seekSentence(-1))
    // Test the modifier rather than trusting the key to arrive uppercased —
    // that varies by layout, and Shift-K clearing the page by accident when it
    // was meant to mark one word known would be a nasty surprise.
    if (k.toLowerCase() === 'k')
      return (e.preventDefault(), e.shiftKey ? turn(true, true) : rate(5))
    if (k === 'i') return (e.preventDefault(), rate(-1))
    if (k === 'o') return (e.preventDefault(), setFixing(true), void 0)
    // 2/3/4 retired: the level is counted from exposure now, not self-rated.
    if (k === '1') return (e.preventDefault(), rate(1))
  }

  // Named in the language you are reading when this reader has the words for
  // it, otherwise in the language of the interface. See morph.ts.
  const grammar = token ? describe(token.morph, grammarLocale(lang, uiLocale())) : ''

  const words = lesson.tokens.filter((t) => t.lemma)
  const unknown = words.filter((t) => t.state === 'new').length
  const last = lesson.page >= lesson.n_pages - 1

  return (
    <main className={token?.lemma ? 'with-panel' : ''}>
      <p className="bar reader-title">
        <button onClick={onBack}>{t('nav.library')}</button>
        <strong dir="auto">{lesson.title}</strong>
        <span>
          {t('reader.pageOf')(lesson.page + 1, lesson.n_pages)} ·{' '}
          {t('reader.newOf')(unknown, words.length)}
        </span>
      </p>
      <div className="reader-tools">
        <span className="bar-actions">
        <button
          disabled={lesson.page === 0}
          title={t('reader.backTitle')}
          onClick={() => load(lesson.page - 1)}
        >
          {t('reader.back')}
        </button>
        {/* Off unless asked for: a translation always on hand means you stop
            reading the French. */}
        <button
          className={english ? 'on' : ''}
          title={t('reader.translateTitle')}
          onClick={async () => {
            if (english) return setEnglish(null)
            // The first translation of a session loads a 300MB model, which
            // takes far longer than the ones after it. Reported as "stuck",
            // which is what silence looks like.
            setEnglishError(
              firstTranslation.current && lang !== 'ar'
                ? t('reader.starting')
                : t('reader.translating'),
            )
            try {
              setEnglish(await translation(id, lesson.page))
              firstTranslation.current = false
              setEnglishError('')
            } catch {
              setEnglishError(t('reader.noTranslator'))
              setEnglish(null)
            }
          }}
        >
          {t('lang.en')}
        </button>
        <button
          className={markOnClick ? 'on' : ''}
          title={t('reader.markOnClickTitle')}
          onClick={() => setMarkOnClick(!markOnClick)}
        >
          {t('reader.markOnClick')}
        </button>
        <button title={t('reader.markPageTitle')} onClick={() => turn(true, true)}>
          {t('reader.markPage')}
        </button>
        <button title={t('reader.nextTitle')} onClick={() => turn(false)}>
          {last ? t('reader.finish') : t('reader.next')}
        </button>
        </span>
      {lang === 'ar' && <StoryPlayer key={id} id={id} lesson={lesson} highlight={setWord} follow={clip => {
        setWord(null)
        setActive(clip?.sent_id ?? null)
        if (!clip) return
        if (clip.page !== lesson.page) void load(clip.page)
        else request.current++ // cancel a pending page turn after a quick skip back
      }} />}
      </div>
      {/* One handler on the container, not one per token. */}
      <div
        className="text"
        ref={text}
        lang={lang}
        dir={lang === 'ar' ? 'rtl' : undefined}
        tabIndex={0}
        onKeyDown={onKey}
        onClick={(e) => {
          const el = (e.target as HTMLElement).closest('[data-i]')
          if (!el) return
          const i = Number(el.getAttribute('data-i'))
          setCursor(i)
          // Only words you have not judged: clicking a word you already know
          // should not quietly demote it back to learning.
          if (markOnClick && lesson.tokens[i]?.state === 'new') rate(1, i)
        }}
        onTouchStart={(e) => {
          const t = e.touches[0]
          swipe.current = t ? { x: t.clientX, y: t.clientY, t: Date.now() } : null
        }}
        onTouchEnd={(e) => {
          // Turn the page with a gesture (report #19). What counts as a swipe
          // rather than a scroll is in reading.ts, where it can be tested.
          const from = swipe.current
          swipe.current = null
          const t = e.changedTouches[0]
          if (!from || !t) return
          const go = swipeAction(from, { x: t.clientX, y: t.clientY, t: Date.now() })
          if (go === 'next') turn(false)
          else if (go === 'back' && lesson.page > 0) load(lesson.page - 1)
        }}
      >
        {english
          ? renderWithGlosses(lesson, cursor, english, active, word)
          // Marking the words in place keeps the text from reflowing on play.
          : render(lesson, cursor, word, word === null ? active : null)}
      </div>
      {englishError && <p className="busy">{englishError}</p>}
      {/* Again at the end of the page, where you are when you have read it. */}
      <p className="bar page-end">
        <button disabled={lesson.page === 0} onClick={() => load(lesson.page - 1)}>
          {t('reader.back')}
        </button>
        <button title={t('reader.markPageTitle')} onClick={() => turn(true, true)}>
          {t('reader.markPage')}
        </button>
        <button title={t('reader.nextTitle')} onClick={() => turn(false)}>
          {last ? t('reader.finish') : t('reader.next')}
        </button>
      </p>

      {token?.lemma && (
        <aside className="panel">
          <p>
            <strong>{token.surface}</strong>
            {token.lemma !== token.surface.toLowerCase() && <em> → {token.lemma}</em>}
            {/* X means "not analysed", which says nothing to a reader */}
            {token.pos !== 'X' && <span className="pos"> {token.pos}</span>}
            {lang === "ar" && <WordAudio key={token.surface} surface={token.surface} />}
            {/* why this form differs from the lemma, not just that it belongs to it */}
            {grammar && <span className="morph">{grammar}</span>}
            <button
              className="ghost"
              onClick={() => {
                const text = sentence()
                if (text) speak(text, lang)
              }}
              title="space"
            >
              {t('reader.hear')}
            </button>
            <button className="ghost" onClick={translateSentence}>
              {t('reader.sentenceEnglish')}
            </button>
            <button className="ghost" onClick={() => setFixing(true)} title="o">
              {t('reader.wrongWord')}
            </button>
            {token.overridden && (
              <button
                className="ghost"
                onClick={async () => {
                  await clearOverride(lang, token.surface)
                  await reload()
                  toText()
                }}
              >
                {t('reader.undoOverride')}
              </button>
            )}
          </p>

          {sentenceEnglish && <p lang="en">{sentenceEnglish}</p>}

          {meaning ? (
            <p className="meaning" lang="en">
              <strong>{meaning.meaning}</strong> <span className="muted">{meaning.say}</span>
            </p>
          ) : (
            glosses && (
              <ol className="glosses">
                {meaning === '' && <li className="muted">{t('reader.looking')}</li>}
                {meaning === null && glosses.length === 0 && (
                  <li className="muted">{t('reader.noEntry')}</li>
                )}
                {glosses.map((g, i) => (
                  <li key={i}>
                    <span className="pos">{g.pos}</span> {g.gloss}
                  </li>
                ))}
              </ol>
            )
          )}

          {fixing && (
            <p>
              <input
                ref={fixBox}
                autoFocus
                value={fix}
                placeholder={t('reader.fixPlaceholder')(token.surface)}
                onChange={(e) => setFix(e.target.value)}
                onKeyDown={onKey}
              />
              <button onClick={saveOverride}>{t('reader.save')}</button>
              <button onClick={() => (setFixing(false), toText())}>{t('reader.cancel')}</button>
            </p>
          )}

          <input
            ref={noteBox}
            value={note}
            placeholder={t('reader.notePlaceholder')}
            onChange={(e) => setNote(e.target.value)}
            onBlur={saveNote}
            onKeyDown={onKey}
          />
          <p className="keys">
            <button onClick={() => rate(1)}>{t('reader.learning')}</button>
            <button onClick={() => rate(5)}>{t('reader.known')}</button>
            <button onClick={() => rate(-1)}>{t('reader.ignore')}</button>
            <button onClick={() => (setCursor(-1), toText())}>{t('reader.esc')}</button>
            {token.state === 'review' && <span className="muted">{t('reader.metOften')}</span>}
          </p>
        </aside>
      )}
    </main>
  )
}

function WordAudio({ surface }: { surface: string }) {
  const [clip, setClip] = useState<{ spoken: string } | null>(null)
  const audio = useRef<HTMLAudioElement>(null)
  useEffect(() => {
    pronunciation(surface).then(setClip).catch(() => setClip(null))
  }, [surface])
  if (!clip) return null
  return (
    <>
      <audio ref={audio} preload="none" src={`/api/dictionary/ar/audio?surface=${encodeURIComponent(surface)}`} />
      <button className="ghost" onClick={() => {
        if (audio.current) {
          audio.current.currentTime = 0
          void audio.current.play()
        }
      }}>▶ {t('reader.wordAudio')}</button>
      {clip.spoken && <bdi>{clip.spoken}</bdi>}
    </>
  )
}
