import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../lib/api'
import { getPreferences } from '../../lib/preferences'

type State = 'idle' | 'loading' | 'playing' | 'paused' | 'error'

const FIRST_PART = 110
const PART = 260

/** Sentence-aligned parts. The first is short so playback starts sooner. */
export function splitForPlayback(text: string): string[] {
  const parts: string[] = []
  for (const sentence of text.match(/[^.!?]+[.!?]*\s*/g) ?? []) {
    const limit = parts.length <= 1 ? FIRST_PART : PART
    const last = parts.at(-1)
    if (last !== undefined && last.length + sentence.length <= limit) parts[parts.length - 1] = last + sentence
    else parts.push(sentence)
  }
  return parts.map((p) => p.trim()).filter(Boolean)
}

/** Reads text aloud with Kokoro, one part at a time while fetching the next.
 * Falls back to the device's own voice if the server cannot speak. */
export function useSpeech() {
  const [state, setState] = useState<State>('idle')
  const [deviceVoice, setDeviceVoice] = useState(false)
  const run = useRef<AbortController | null>(null)
  const audio = useRef<HTMLAudioElement | null>(null)

  const stop = useCallback(() => {
    run.current?.abort()
    audio.current?.pause()
    audio.current = null
    window.speechSynthesis?.cancel()
    setState('idle')
  }, [])

  useEffect(() => stop, [stop])

  const playBlob = (blob: Blob, signal: AbortSignal) =>
    new Promise<void>((resolve, reject) => {
      const url = URL.createObjectURL(blob)
      const player = new Audio(url)
      player.playbackRate = getPreferences().speed
      audio.current = player
      const finish = (settle: () => void) => {
        URL.revokeObjectURL(url)
        settle()
      }
      player.onended = () => finish(resolve)
      player.onerror = () => finish(() => reject(new Error('Playback failed')))
      signal.addEventListener('abort', () => finish(resolve), { once: true })
      player.play().then(() => setState('playing'), reject)
    })

  const speakOnDevice = (text: string, signal: AbortSignal) =>
    new Promise<void>((resolve, reject) => {
      if (!window.speechSynthesis) return reject(new Error('No device voice'))
      setDeviceVoice(true)
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = 'en'
      utterance.rate = getPreferences().speed
      utterance.onstart = () => setState('playing')
      utterance.onend = () => resolve()
      utterance.onerror = () => (signal.aborted ? resolve() : reject(new Error('Device voice failed')))
      window.speechSynthesis.speak(utterance)
    })

  const play = useCallback(
    async (text: string) => {
      stop()
      const controller = new AbortController()
      run.current = controller
      const { signal } = controller
      setDeviceVoice(false)
      setState('loading')

      const parts = splitForPlayback(text)
      // Null on any failure, so one bad part falls back instead of rejecting
      // unobserved while an earlier part is still playing.
      const fetchPart = (i: number) =>
        i < parts.length ? api.synthesize(parts[i], signal).catch(() => null) : Promise.resolve(null)
      try {
        let next = fetchPart(0)
        for (let i = 0; i < parts.length; i++) {
          const blob = await next
          if (signal.aborted) return
          if (!blob) {
            await speakOnDevice(parts.slice(i).join(' '), signal)
            break
          }
          next = fetchPart(i + 1)
          await playBlob(blob, signal)
          if (signal.aborted) return
          if (i + 1 < parts.length) setState('loading')
        }
        if (!signal.aborted) setState('idle')
      } catch {
        if (!signal.aborted) setState('error')
      }
    },
    [stop],
  )

  const toggle = () => {
    if (state === 'playing') {
      if (deviceVoice) window.speechSynthesis.pause()
      else audio.current?.pause()
      setState('paused')
    } else if (state === 'paused') {
      if (deviceVoice) window.speechSynthesis.resume()
      else void audio.current?.play()
      setState('playing')
    }
  }

  return { state, deviceVoice, play, toggle, stop }
}
