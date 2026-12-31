import { useEffect, useState } from 'react'
import { courseSuggestions, dismissSuggestion } from './api'
import { t } from './i18n'

export default function Suggestions() {
  const [words, setWords] = useState<string[] | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    courseSuggestions().then(setWords).catch(() => setFailed(true))
  }, [])

  async function dismiss(word: string) {
    try {
      await dismissSuggestion(word)
      setWords(list => list?.filter(w => w !== word) ?? null)
      setPicked(list => list.filter(w => w !== word))
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }

  if (!words?.length) return failed ? <p>{t('course.error')}</p> : null
  return (
    <details>
      <summary>{t('course.title')} ({words.length})</summary>
      {failed && <p role="alert">{t('course.error')}</p>}
      {words.map(word => (
        <p className="bar" key={word}>
          <label>
            <input type="checkbox" checked={picked.includes(word)}
              onChange={e => setPicked(e.target.checked
                ? [...picked, word] : picked.filter(w => w !== word))} />
            <bdi lang="ar">{word}</bdi>
          </label>
          <button onClick={() => dismiss(word)}>{t('course.dismiss')}</button>
        </p>
      ))}
      {picked.length > 0 && (
        <a download="suggestions.txt"
          href={'data:text/plain;charset=utf-8,' + encodeURIComponent(picked.join('\n'))}>
          {t('course.export')} ({picked.length})
        </a>
      )}
    </details>
  )
}
