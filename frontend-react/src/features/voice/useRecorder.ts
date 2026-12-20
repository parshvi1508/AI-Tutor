import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../lib/api'

const MAX_SECONDS = 60
const BARS = 24
const MIME_TYPES = ['audio/webm', 'audio/mp4']

type State = 'idle' | 'starting' | 'recording' | 'transcribing'

/** Microphone capture followed by transcription. `levels` drives the waveform
 * from the real signal, 0 to 1, newest last. */
export function useRecorder(onTranscript: (text: string) => void) {
  const [state, setState] = useState<State>('idle')
  const [error, setError] = useState('')
  const [seconds, setSeconds] = useState(0)
  const [levels, setLevels] = useState<number[]>([])
  const recorder = useRef<MediaRecorder | null>(null)
  const cleanup = useRef<() => void>(() => {})
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      cleanup.current()
    }
  }, [])

  const transcribe = useCallback(
    async (audio: Blob) => {
      const controller = new AbortController()
      cleanup.current = () => controller.abort()
      setState('transcribing')
      try {
        const { text } = await api.transcribe(audio, controller.signal)
        if (!mounted.current || controller.signal.aborted) return
        if (text.trim()) onTranscript(text.trim())
        else setError('No speech was heard. Try again closer to the microphone, or type your question.')
      } catch (err) {
        if (mounted.current && !controller.signal.aborted) setError(`${err instanceof Error ? err.message : 'Transcription failed.'} You can type your question instead.`)
      } finally {
        if (mounted.current && !controller.signal.aborted) setState('idle')
      }
    },
    [onTranscript],
  )

  const start = useCallback(async () => {
    setError('')
    setState('starting')
    let cancelled = false
    cleanup.current = () => { cancelled = true }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      if (cancelled) return
      setState('idle')
      setError('ELYRA cannot use your microphone. Allow access in your browser settings, or type your question.')
      return
    }
    const stopTracks = () => stream.getTracks().forEach(track => track.stop())
    if (cancelled || !mounted.current) return stopTracks()
    cleanup.current = stopTracks
    const fail = () => {
      cleanup.current()
      setState('idle')
      setError('Recording failed. Check your microphone or type your question.')
    }
    try {
      const context = new AudioContext()
      cleanup.current = () => {
        stopTracks()
        void context.close()
      }
      const analyser = context.createAnalyser()
      context.createMediaStreamSource(stream).connect(analyser)
      const samples = new Uint8Array(analyser.fftSize)
      const startedAt = Date.now()
      const meter = setInterval(() => {
        analyser.getByteTimeDomainData(samples)
        const peak = samples.reduce((max, s) => Math.max(max, Math.abs(s - 128)), 0) / 128
        setLevels((all) => [...all, peak].slice(-BARS))
        const elapsed = Math.floor((Date.now() - startedAt) / 1000)
        setSeconds(elapsed)
        if (elapsed >= MAX_SECONDS && recorder.current?.state === 'recording') recorder.current?.stop()
      }, 80)

      const mimeType = MIME_TYPES.find((t) => MediaRecorder.isTypeSupported(t))
      const media = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      const chunks: Blob[] = []
      const release = () => {
        clearInterval(meter)
        stopTracks()
        if (context.state !== 'closed') void context.close()
      }
      media.ondataavailable = (e) => chunks.push(e.data)
      media.onstop = () => {
        release()
        void transcribe(new Blob(chunks, { type: media.mimeType }))
      }
      // Leaving the page, or cancelling, must never leave the microphone live.
      cleanup.current = () => {
        media.onstop = null
        if (media.state !== 'inactive') media.stop()
        release()
      }
      recorder.current = media
      if (!mounted.current) return cleanup.current()
      setLevels([])
      setSeconds(0)
      media.onerror = fail
      media.start()
    } catch {
      return fail()
    }
    setState('recording')
  }, [transcribe])

  return {
    state,
    error,
    seconds,
    levels,
    maxSeconds: MAX_SECONDS,
    start,
    stop: () => recorder.current?.state === 'recording' && recorder.current.stop(),
    cancel: () => {
      cleanup.current()
      setState('idle')
    },
  }
}
