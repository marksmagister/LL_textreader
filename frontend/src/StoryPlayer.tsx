import { useEffect, useRef, useState } from 'react'
import { storyAudio, type Clip } from './api'
import { t } from './i18n'
import { stop } from './speak'

import { afterClip, type Playback } from './reading'

export default function StoryPlayer({ id, follow }: {
  id: number
  follow: (clip: Clip) => void
}) {
  const [clips, setClips] = useState<Clip[]>([])
  const [index, setIndex] = useState(0)
  const [waiting, setWaiting] = useState(false)
  const [failed, setFailed] = useState(false)
  const audio = useRef<HTMLAudioElement>(null)
  const timer = useRef<ReturnType<typeof afterClip>>(undefined)
  const mode = useRef<Playback>('single')

  useEffect(() => {
    let live = true
    storyAudio(id).then(rows => {
      if (live) setClips(rows.filter(row => row.available))
    }).catch(() => {}) // optional, keep the reader usable
    return () => {
      live = false
      clearTimeout(timer.current)
    }
  }, [id])

  useEffect(() => {
    const player = audio.current
    return () => player?.pause()
  }, [clips])

  if (!clips.length) return null

  function cancelWait() {
    clearTimeout(timer.current)
    setWaiting(false)
  }

  function play(i: number, how: Playback) {
    cancelWait()
    const player = audio.current
    if (!player || !clips[i]) return
    stop()
    mode.current = how
    setFailed(false)
    setIndex(i)
    follow(clips[i])
    player.src = `/api/lessons/${id}/audio/${clips[i].sent_id}`
    void player.play().catch(error => {
      if (error.name !== 'AbortError') setFailed(true)
    })
  }

  function ended() {
    const how = mode.current
    if (how === 'shadow') setWaiting(true)
    timer.current = afterClip(how, audio.current!.duration, () => play(index + 1, how))
  }

  return (
    <div className="story-player">
      <button onClick={() => play(0, 'story')}>{t('audio.story')}</button>
      <button onClick={() => play(index, 'shadow')}>{t('audio.shadow')}</button>
      <select aria-label={t('audio.sentence')} dir="rtl" value={index}
        onChange={e => play(Number(e.target.value), 'single')}>
        {clips.map((clip, i) => <option key={clip.sent_id} value={i}>{i + 1}. {clip.text}</option>)}
      </select>
      <button onClick={() => play(index, 'single')}>{t('audio.replay')}</button>
      <button disabled={index + 1 === clips.length} onClick={() => play(index + 1, 'single')}>
        {t('audio.next')}
      </button>
      <audio controls ref={audio} onEnded={ended} onPlay={cancelWait} onError={() => setFailed(true)} />
      {waiting && <button onClick={cancelWait}>{t('audio.wait')}</button>}
      {failed && <span role="alert">{t('audio.error')}</span>}
    </div>
  )
}
