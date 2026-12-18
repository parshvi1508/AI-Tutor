import { Loader2, Mic, Square } from 'lucide-react'
import { useRef, useState } from 'react'
import { api } from '../lib/api'

export function VoiceButton({ onTranscript }: { onTranscript: (text: string) => void }) {
  const [recording, setRecording] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const mediaRecorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])

  async function startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      chunks.current = []
      const recorder = new MediaRecorder(stream)
      recorder.ondataavailable = e => chunks.current.push(e.data)
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop())
        const blob = new Blob(chunks.current, { type: 'audio/webm' })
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
    } catch {
      alert('Microphone access denied or unavailable')
    }
  }

  function stopRecording() {
    mediaRecorder.current?.stop()
    setRecording(false)
  }

  if (transcribing) {
    return (
      <button disabled className="rounded-full bg-slate-100 p-2.5">
        <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
      </button>
    )
  }

  return (
    <button
      type="button"
      onClick={recording ? stopRecording : startRecording}
      className={`relative rounded-full p-2.5 transition ${
        recording
          ? 'bg-red-500 text-white'
          : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
      }`}
      title={recording ? 'Stop recording' : 'Record voice question'}
    >
      {recording && (
        <span className="absolute inset-0 animate-ping rounded-full bg-red-400 opacity-75" />
      )}
      {recording ? <Square className="relative h-5 w-5" /> : <Mic className="relative h-5 w-5" />}
    </button>
  )
}
