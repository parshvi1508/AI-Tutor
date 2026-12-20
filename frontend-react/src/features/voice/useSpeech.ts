import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../lib/api'
import { getPreferences } from '../../lib/preferences'

type State = 'idle' | 'loading' | 'playing' | 'paused' | 'error'

const FIRST_PART = 110
const PART = 180

/** How long a listener waits before the device's own voice takes over. The
 * first wait is longer because the server may have to load its voice model. */
const FIRST_WAIT_MS = 10_000
const NEXT_WAIT_MS = 2500

/** Set once the server falls behind, so later answers on this page start with
 * the device voice instead of waiting, then changing voice part-way through. */
let serverTooSlow = false

/** Some embedded browsers list voices but never speak. */
let deviceVoiceBroken = false

const hasDeviceVoice = () => !deviceVoiceBroken && !!window.speechSynthesis?.getVoices().length

/** The part if it arrives in time, else null. Without a device voice to fall
 * back on, waiting is the better option. */
function inTime(part: Promise<Blob | null>, ms: number): Promise<Blob | null> {
  if (!hasDeviceVoice()) return part
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      serverTooSlow = true
      resolve(null)
    }, ms)
    void part.then((blob) => {
      clearTimeout(timer)
      resolve(blob)
    })
  })
}

/** Parts that end where a reader would pause: sentence ends, commas, colons.
 * The first is short so playback starts sooner. */
export function splitForPlayback(text: string): string[] {
  const parts: string[] = []
  for (const phrase of text.match(/[^.!?,;:]+[.!?,;:]*\s*/g) ?? []) {
    const limit = parts.length <= 1 ? FIRST_PART : PART
    const last = parts.at(-1)
    if (last !== undefined && last.length + phrase.length <= limit) parts[parts.length - 1] = last + phrase
    else parts.push(phrase)
  }
  return parts.map((p) => p.trim()).filter(Boolean)
}

/** Reads text aloud with Kokoro, one part at a time while fetching the next.
 * Falls back to the device's own voice if the server cannot speak, or cannot
 * keep up with playback. */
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

  useEffect(() => {
    // Browsers load voices lazily; the first call starts that.
    window.speechSynthesis?.getVoices()
    return stop
  }, [stop])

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
      player.play().then(() => {
        if (!signal.aborted) setState('playing')
      }, () => finish(() => reject(new Error('Playback blocked'))))
    })

  /** Resolves to whether the device actually spoke. */
  const speakOnDevice = (text: string, signal: AbortSignal, onStart: () => void) =>
    new Promise<boolean>((resolve) => {
      if (!hasDeviceVoice()) return resolve(false)
      let started = false
      const timer = setTimeout(() => {
        if (!started && !signal.aborted) {
          deviceVoiceBroken = true
          window.speechSynthesis.cancel()
          resolve(false)
        }
      }, 5000)
      signal.addEventListener('abort', () => { clearTimeout(timer); resolve(false) }, { once: true })
      const finish = () => {
        clearTimeout(timer)
        if (signal.aborted) return resolve(false)
        deviceVoiceBroken ||= !started
        resolve(started)
      }
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = 'en'
      utterance.rate = getPreferences().speed
      utterance.onstart = () => {
        clearTimeout(timer)
        if (signal.aborted) return
        started = true
        setDeviceVoice(true)
        setState('playing')
        onStart()
      }
      utterance.onend = finish
      utterance.onerror = finish
      window.speechSynthesis.speak(utterance)
    })

  const play = useCallback(
    async (text: string) => {
      stop()
      const controller = new AbortController()
      run.current = controller
      const { signal } = controller
      const requests = new AbortController()
      signal.addEventListener('abort', () => requests.abort(), { once: true })
      setDeviceVoice(false)
      setState('loading')

      const parts = splitForPlayback(text)
      // Null on any failure, so one bad part falls back instead of rejecting
      // unobserved while an earlier part is still playing.
      const fetchPart = (i: number) =>
        i < parts.length && !(serverTooSlow && hasDeviceVoice())
          ? api.synthesize(parts[i], requests.signal).catch(() => null)
          : Promise.resolve(null)
      try {
        let next = fetchPart(0)
        for (let i = 0; i < parts.length; i++) {
          let blob = await inTime(next, i === 0 ? FIRST_WAIT_MS : NEXT_WAIT_MS)
          if (signal.aborted) return
          if (!blob) {
            const spoken = await speakOnDevice(parts.slice(i).join(' '), signal, () => requests.abort())
            if (signal.aborted) return
            if (spoken) break
            blob = (await next) ?? (await fetchPart(i))
            if (signal.aborted) return
            if (!blob) throw new Error('No voice available')
          }
          next = fetchPart(i + 1)
          try {
            await playBlob(blob, signal)
          } catch (error) {
            if (signal.aborted) return
            if (await speakOnDevice(parts.slice(i).join(' '), signal, () => requests.abort())) break
            throw error
          }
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
      else void audio.current?.play().catch(() => { stop(); setState('error') })
      setState('playing')
    }
  }

  return { state, deviceVoice, play, toggle, stop }
}
