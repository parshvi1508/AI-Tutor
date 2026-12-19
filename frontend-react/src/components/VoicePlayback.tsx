import { Loader2, Pause, Play, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'

type PlaybackState = 'idle' | 'loading' | 'playing' | 'paused' | 'error'

export function VoicePlayback({ text }: { text: string }) {
  const [state, setState] = useState<PlaybackState>('idle')
  const [hasAudio, setHasAudio] = useState(false)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const urlRef = useRef<string | null>(null)

  useEffect(() => {
    return () => {
      audioRef.current?.pause()
      if (urlRef.current) URL.revokeObjectURL(urlRef.current)
    }
  }, [])

  async function ensureAudio(): Promise<HTMLAudioElement | null> {
    if (audioRef.current) return audioRef.current
    const res = await api.synthesize(text)
    if (!res.ok) throw new Error('Speech synthesis failed')
    // The backend falls back to {text, audio: null} JSON when TTS is
    // unavailable (voice failure never blocks text-based learning) -- that
    // has no audio to play.
    if (!(res.headers.get('content-type') || '').includes('audio')) return null

    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    urlRef.current = url
    const audio = new Audio(url)
    audio.onended = () => setState('idle')
    audioRef.current = audio
    setHasAudio(true)
    return audio
  }

  async function handlePlayPause() {
    if (state === 'playing') {
      audioRef.current?.pause()
      setState('paused')
      return
    }
    setState('loading')
    try {
      const audio = await ensureAudio()
      if (!audio) {
        setState('error')
        return
      }
      audio.playbackRate = Number(localStorage.getItem('voice_speed') || '1')
      await audio.play()
      setState('playing')
    } catch {
      setState('error')
    }
  }

  function handleReplay() {
    const audio = audioRef.current
    if (!audio) return
    audio.currentTime = 0
    audio.playbackRate = Number(localStorage.getItem('voice_speed') || '1')
    void audio.play()
    setState('playing')
  }

  if (localStorage.getItem('voice_enabled') === 'false') return null

  return (
    <div className="mt-2 flex items-center gap-2">
      <button
        type="button"
        onClick={handlePlayPause}
        title={state === 'playing' ? 'Pause' : 'Listen'}
        className="flex items-center gap-1 rounded-full bg-ivory px-2.5 py-1 text-xs font-medium text-ink/60 transition hover:bg-lavender/15"
      >
        {state === 'loading' ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
        ) : state === 'playing' ? (
          <Pause className="h-3.5 w-3.5" />
        ) : (
          <Play className="h-3.5 w-3.5" />
        )}
        {state === 'playing' ? 'Pause' : 'Listen'}
      </button>
      {hasAudio && (
        <button
          type="button"
          onClick={handleReplay}
          title="Replay"
          className="rounded-full p-1.5 text-ink/40 transition hover:bg-lavender/15 hover:text-ink/60"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      )}
      {state === 'error' && <span className="text-xs text-peach">Voice unavailable</span>}
    </div>
  )
}
