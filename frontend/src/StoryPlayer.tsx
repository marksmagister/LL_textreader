import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { storyAudio, storyTiming, type Clip } from './api'
import { t } from './i18n'
import { wordTimes } from './reading'
import { stop } from './speak'
import type { LessonDetail } from './types'

export default function StoryPlayer({ id, lesson, follow, highlight }: {
  id: number
  lesson: LessonDetail
  follow: (clip: Clip | null) => void
  highlight: (word: number | null) => void
}) {
  const [clips, setClips] = useState<Clip[]>([])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [failed, setFailed] = useState(false)
  const [timing, setTiming] = useState<{ clip: Clip; data: unknown }>()
  const audio = useRef<HTMLAudioElement>(null)
  const clip = clips[index]

  useEffect(() => {
    let live = true
    storyAudio(id).then(rows => {
      if (live) setClips(rows.filter(row => row.available))
    }).catch(() => {}) // optional, keep the reader usable
    return () => { live = false }
  }, [id])

  useEffect(() => {
    const player = audio.current
    return () => player?.pause()
  }, [clips])

  useEffect(() => {
    if (!clip) return
    let live = true
    storyTiming(id, clip.sent_id).then(data => {
      if (live) setTiming({ clip, data })
    }).catch(() => {}) // missing or invalid JSON leaves the sentence highlighted
    return () => { live = false }
  }, [id, clip])

  useLayoutEffect(() => {
    const player = audio.current
    if (!playing || !player || timing?.clip !== clip) return
    const words = wordTimes(lesson, clip.sent_id, clip.text, timing.data)
    if (!words.length) return
    // Only the visual cue needs animation frames. Playback runs independently.
    let frame: number
    const tick = () => {
      const now = player.currentTime
      // Between words, leave the text clear instead of flashing the sentence.
      highlight(words.find(w => w.start <= now && now < w.end)?.idx ?? -1)
      frame = requestAnimationFrame(tick)
    }
    tick()
    return () => cancelAnimationFrame(frame)
  }, [clip, timing, lesson, playing, highlight])

  if (!clip) return null

  function fail() {
    setPlaying(false)
    setFailed(true)
    follow(null)
  }

  function play(i: number, resume = false) {
    const player = audio.current
    if (!player || !clips[i]) return
    stop()
    setFailed(false)
    setIndex(i)
    follow(clips[i])
    if (!resume || !player.src || failed) player.src = `/api/lessons/${id}/audio/${clips[i].sent_id}`
    void player.play().catch(error => {
      if (error.name !== 'AbortError') fail()
    })
  }

  function toggle() {
    const player = audio.current
    if (!player) return
    if (!player.paused) player.pause()
    else if (player.ended) play(0)
    else play(index, true)
  }

  function ended() {
    if (index + 1 < clips.length) play(index + 1)
    else follow(null)
  }

  const label = playing ? t('audio.pause') : t('audio.story')
  return (
    <div className="story-player">
      <button title={t('audio.previous')} aria-label={t('audio.previous')} disabled={!index}
        onClick={() => play(index - 1)}>
        <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M5 4h2v16H5z M19 4v16L8 12z" /></svg>
      </button>
      <button className="story-toggle" title={label} aria-label={label}
        onClick={toggle}>
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d={playing ? 'M5 4h5v16H5z M14 4h5v16h-5z' : 'M6 3v18l15-9z'} />
        </svg>
      </button>
      <button title={t('audio.next')} aria-label={t('audio.next')} disabled={index + 1 === clips.length}
        onClick={() => play(index + 1)}>
        <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M17 4h2v16h-2z M5 4v16l11-8z" /></svg>
      </button>
      <button title={t('audio.replay')} aria-label={t('audio.replay')} onClick={() => play(index)}>↻</button>
      <select aria-label={t('audio.sentence')} value={index} onChange={e => play(Number(e.target.value))}>
        {clips.map((row, i) => <option key={row.sent_id} value={i}>{i + 1} / {clips.length}</option>)}
      </select>
      <audio ref={audio} onEnded={ended} onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)} onError={fail} />
      {failed && <span role="alert">{t('audio.error')}</span>}
    </div>
  )
}
