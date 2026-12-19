import { Loader2, Pause, Play, RotateCcw, Square, Volume2 } from 'lucide-react'
import { Button, IconButton } from '../../components/ui/Button'
import { useSpeech } from './useSpeech'

export function SpeechControls({ text }: { text: string }) {
  const { state, deviceVoice, play, toggle, stop } = useSpeech()
  const start = () => void play(text)

  if (state === 'idle' || state === 'error') {
    return (
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" onClick={start}>
          <Volume2 aria-hidden className="size-4" /> Listen
        </Button>
        {state === 'error' && (
          <span role="status" className="text-sm text-muted">
            Audio is unavailable right now. The text above is complete.
          </span>
        )}
      </div>
    )
  }
  return (
    <div className="flex items-center gap-1">
      <Button variant="secondary" size="sm" onClick={toggle} disabled={state === 'loading'}>
        {state === 'loading' && <Loader2 aria-hidden className="size-4 animate-spin" />}
        {state === 'playing' && <Pause aria-hidden className="size-4" />}
        {state === 'paused' && <Play aria-hidden className="size-4" />}
        {state === 'loading' ? 'Preparing audio' : state === 'playing' ? 'Pause' : 'Resume'}
      </Button>
      <IconButton label="Start again" onClick={start} className="size-9!">
        <RotateCcw aria-hidden className="size-4" />
      </IconButton>
      <IconButton label="Stop reading" onClick={stop} className="size-9!">
        <Square aria-hidden className="size-4" />
      </IconButton>
      {deviceVoice && <span className="text-xs text-muted">Using your device's voice</span>}
    </div>
  )
}
