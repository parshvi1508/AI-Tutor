import { Loader2, Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'

const MAX_RECORDING_MS = 120_000
const MIME_CANDIDATES = ['audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']

function pickMimeType(): string | undefined {
  return MIME_CANDIDATES.find(t => MediaRecorder.isTypeSupported(t))
}

export function VoiceButton({ onTranscript }: { onTranscript: (text: string) => void }) {
  const [recording, setRecording] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const mediaRecorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const maxTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    return () => {
      // Unmounting mid-recording (e.g. navigating away) must not leave the mic live.
      if (maxTimer.current) clearTimeout(maxTimer.current)
      const recorder = mediaRecorder.current
      if (recorder && recorder.state !== 'inactive') {
        recorder.stream.getTracks().forEach(t => t.stop())
        recorder.stop()
      }
    }
  }, [])

  async function startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      chunks.current = []
      const mimeType = pickMimeType()
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      recorder.ondataavailable = e => chunks.current.push(e.data)
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop())
        if (maxTimer.current) clearTimeout(maxTimer.current)
        const blob = new Blob(chunks.current, { type: mimeType || 'audio/webm' })
        setTranscribing(true)
        try {
          const result = await api.transcribe(blob)
          onTranscript(result.text)
        } catch {
          // transcription failure never blocks text-based learning
        } finally {
          setTranscribing(false)
        }
      }
      recorder.start()
      mediaRecorder.current = recorder
      setRecording(true)
      maxTimer.current = setTimeout(() => stopRecording(), MAX_RECORDING_MS)
    } catch {
      alert('Microphone access denied or unavailable')
    }
  }

  function stopRecording() {
    mediaRecorder.current?.stop()
    if (maxTimer.current) clearTimeout(maxTimer.current)
    setRecording(false)
  }

  if (transcribing) {
    return (
      <button disabled className="rounded-full bg-ivory p-2.5">
        <Loader2 className="h-5 w-5 animate-spin text-ink/40" />
      </button>
    )
  }

  return (
    <button
      type="button"
      onClick={recording ? stopRecording : startRecording}
      className={`relative rounded-full p-2.5 transition ${
        recording
          ? 'bg-peach text-ink'
          : 'bg-ivory text-ink/60 hover:bg-lavender/15'
      }`}
      title={recording ? 'Stop recording' : 'Record voice question'}
    >
      {recording && (
        <span className="absolute inset-0 animate-ping rounded-full bg-peach/60 opacity-75" />
      )}
      {recording ? <Square className="relative h-5 w-5" /> : <Mic className="relative h-5 w-5" />}
    </button>
  )
}
