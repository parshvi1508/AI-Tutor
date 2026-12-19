import { ArrowUp, Loader2, Mic, Square, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Button, IconButton } from '../../components/ui/Button'
import { Notice } from '../../components/ui/Feedback'
import { useRecorder } from '../voice/useRecorder'

const MAX_CHARS = 2000

function Recording({ levels, seconds, max }: { levels: number[]; seconds: number; max: number }) {
  return (
    <div role="status" className="flex min-h-11 flex-1 items-center gap-3 px-2">
      <span className="sr-only">Recording</span>
      <div aria-hidden className="flex h-8 flex-1 items-center justify-end gap-1 overflow-hidden">
        {levels.map((level, i) => (
          <span key={i} className="w-1 shrink-0 rounded-full bg-violet" style={{ height: `${Math.max(10, Math.min(100, level * 220))}%` }} />
        ))}
      </div>
      <span className="font-mono text-sm tabular-nums text-muted">
        {seconds}s / {max}s
      </span>
    </div>
  )
}

/** Question box. Speech lands here as editable text, never sent directly, so
 * the student can correct a misheard word first. */
export function Composer({
  busy,
  startWithVoice,
  onAsk,
  onStop,
}: {
  busy: boolean
  startWithVoice: boolean
  onAsk: (question: string) => void
  onStop: () => void
}) {
  const [text, setText] = useState('')
  const [heard, setHeard] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)

  const onTranscript = useCallback((transcript: string) => {
    setText((current) => (current.trim() ? `${current.trim()} ${transcript}` : transcript).slice(0, MAX_CHARS))
    setHeard(true)
    requestAnimationFrame(() => input.current?.focus())
  }, [])
  const mic = useRecorder(onTranscript)
  const recording = mic.state === 'recording'

  useEffect(() => {
    const box = input.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${Math.min(box.scrollHeight, 160)}px`
  }, [text, recording])

  function submit() {
    if (!text.trim() || busy) return
    onAsk(text)
    setText('')
    setHeard(false)
  }

  return (
    <div className="mx-auto w-full max-w-3xl space-y-2 px-4 pb-4 pt-2">
      {mic.error && <Notice>{mic.error}</Notice>}
      {startWithVoice && mic.state === 'idle' && !text && !mic.error && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-lavender/30 px-4 py-3">
          <p className="text-sm">Say your question out loud. You can fix the text before sending it.</p>
          <Button size="sm" onClick={mic.start}>
            <Mic aria-hidden className="size-4" /> Start speaking
          </Button>
        </div>
      )}
      {heard && text && (
        <p role="status" className="px-1 text-sm text-muted">
          Here is what I heard. Edit anything that is wrong, then send.
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
        className="flex items-end gap-1 rounded-2xl border border-ink/20 bg-paper p-2 shadow-card focus-within:border-violet"
      >
        {recording ? (
          <Recording levels={mic.levels} seconds={mic.seconds} max={mic.maxSeconds} />
        ) : (
          <textarea
            ref={input}
            rows={1}
            value={text}
            maxLength={MAX_CHARS}
            aria-label="Ask a question about this textbook"
            placeholder={mic.state === 'transcribing' ? 'Turning your speech into text' : 'Ask anything from your textbook'}
            disabled={mic.state === 'transcribing'}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                submit()
              }
            }}
            className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 font-reading outline-none placeholder:text-muted"
          />
        )}

        {recording ? (
          <>
            <IconButton label="Discard recording" onClick={mic.cancel} className="size-11!">
              <X aria-hidden className="size-5" />
            </IconButton>
            <Button onClick={mic.stop} variant="accent">
              <Square aria-hidden className="size-4" /> Done
            </Button>
          </>
        ) : (
          <>
            <IconButton
              label="Ask by voice"
              onClick={mic.start}
              disabled={mic.state !== 'idle' || busy}
              className="size-11! bg-lavender/40 text-ink!"
            >
              {mic.state === 'idle' ? (
                <Mic aria-hidden className="size-5" />
              ) : (
                <Loader2 aria-hidden className="size-5 animate-spin" />
              )}
            </IconButton>
            {busy ? (
              <IconButton label="Stop answering" onClick={onStop} className="size-11! bg-ink text-ivory! hover:bg-ink/85!">
                <Square aria-hidden className="size-4" />
              </IconButton>
            ) : (
              <button
                type="submit"
                aria-label="Send question"
                title="Send question"
                disabled={!text.trim()}
                className="inline-flex size-11 shrink-0 items-center justify-center rounded-xl bg-ink text-ivory transition duration-150 hover:bg-ink/85 disabled:opacity-35"
              >
                <ArrowUp aria-hidden className="size-5" />
              </button>
            )}
          </>
        )}
      </form>
    </div>
  )
}
