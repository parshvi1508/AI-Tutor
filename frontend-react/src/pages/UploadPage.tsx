import { CheckCircle, FileUp, Loader2, Upload, XCircle } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'

type UploadStage = 'idle' | 'uploading' | 'processing' | 'completed' | 'failed'

const STAGES = ['uploading', 'processing', 'completed'] as const
const RESUME_KEY = 'upload_in_progress'

function saveResumeState(docId: string, filename: string) {
  localStorage.setItem(RESUME_KEY, JSON.stringify({ docId, filename }))
}
function clearResumeState() {
  localStorage.removeItem(RESUME_KEY)
}
function readResumeState(): { docId: string; filename: string } | null {
  const raw = localStorage.getItem(RESUME_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

export function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [stage, setStage] = useState<UploadStage>('idle')
  const [docId, setDocId] = useState<string | null>(null)
  const [resumedFilename, setResumedFilename] = useState<string | null>(null)
  const [uploadFraction, setUploadFraction] = useState(0)
  const [error, setError] = useState('')
  const [dragActive, setDragActive] = useState(false)
  const [lowConfidencePages, setLowConfidencePages] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  // A page reload mid-processing shouldn't lose track of an upload that's
  // still running server-side (spec: progress must survive a refresh).
  useEffect(() => {
    const resumed = readResumeState()
    if (resumed) {
      setDocId(resumed.docId)
      setResumedFilename(resumed.filename)
      setStage('processing')
    }
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragActive(false)
    const f = e.dataTransfer.files[0]
    if (f?.type === 'application/pdf') setFile(f)
    else setError('Only PDF files are accepted')
  }, [])

  async function handleUpload() {
    if (!file) return
    setError('')
    setStage('uploading')
    setUploadFraction(0)

    try {
      const res = await api.uploadDocumentWithProgress(file, setUploadFraction)
      setDocId(res.document_id)
      saveResumeState(res.document_id, file.name)
      setStage('processing')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
      setStage('failed')
    }
  }

  useEffect(() => {
    if (stage !== 'processing' || !docId) return

    const POLL_INTERVAL_MS = 2000
    const MAX_CONSECUTIVE_FAILURES = 5
    const MAX_WAIT_MS = 10 * 60 * 1000 // give up after 10 minutes of "still processing"
    const startedAt = Date.now()
    let consecutiveFailures = 0
    let cancelled = false
    let timeoutId: ReturnType<typeof setTimeout> | undefined

    // Recursive setTimeout, not setInterval: a setInterval callback fires on
    // a fixed clock regardless of whether the previous request finished, so
    // a slow network could pile up overlapping documentStatus calls. This
    // schedules the next poll only after the current one settles.
    async function poll() {
      if (cancelled) return
      try {
        const status = await api.documentStatus(docId!)
        if (cancelled) return
        consecutiveFailures = 0
        if (status.status === 'completed') {
          setLowConfidencePages(status.low_confidence_pages || 0)
          setStage('completed')
          clearResumeState()
          return
        }
        if (status.status === 'failed') {
          setError(status.error_message || 'Processing failed')
          setStage('failed')
          clearResumeState()
          return
        }
      } catch (err) {
        consecutiveFailures += 1
        if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
          setError(
            err instanceof Error
              ? `Lost connection while checking status: ${err.message}`
              : 'Lost connection while checking status',
          )
          setStage('failed')
          return
        }
      }

      if (Date.now() - startedAt >= MAX_WAIT_MS) {
        setError('Still processing after 10 minutes. It may still finish -- check back from your document list.')
        setStage('failed')
        return
      }

      timeoutId = setTimeout(poll, POLL_INTERVAL_MS)
    }

    timeoutId = setTimeout(poll, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      if (timeoutId) clearTimeout(timeoutId)
    }
  }, [stage, docId])

  const stageIndex = STAGES.indexOf(stage as typeof STAGES[number])

  return (
    <div className="mx-auto max-w-xl p-6 font-jakarta">
      <h1 className="mb-6 font-display text-2xl italic text-ink">Upload Textbook</h1>

      {stage === 'idle' && (
        <>
          <div
            onDragOver={e => { e.preventDefault(); setDragActive(true) }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-12 text-center transition ${
              dragActive
                ? 'border-lavender bg-lavender/10'
                : 'border-ink/15 hover:border-lavender/60 hover:bg-ink/[0.02]'
            }`}
          >
            <FileUp className="mx-auto h-10 w-10 text-ink/30" />
            <p className="mt-3 text-sm font-medium text-ink/70">
              Drag & drop a PDF here, or click to browse
            </p>
            <p className="mt-1 text-xs text-ink/40">Max 100MB</p>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={e => {
                const f = e.target.files?.[0]
                if (f) setFile(f)
              }}
            />
          </div>

          {file && (
            <div className="mt-4 flex items-center justify-between rounded-lg border border-ink/10 bg-white p-3">
              <div className="flex items-center gap-2">
                <Upload className="h-4 w-4 text-lavender" />
                <span className="text-sm font-medium text-ink">{file.name}</span>
                <span className="text-xs text-ink/40">
                  ({(file.size / 1024 / 1024).toFixed(1)} MB)
                </span>
              </div>
              <button
                onClick={handleUpload}
                className="rounded-lg bg-ink px-4 py-1.5 text-sm font-medium text-ivory hover:bg-ink/90"
              >
                Upload
              </button>
            </div>
          )}
        </>
      )}

      {(stage === 'uploading' || stage === 'processing' || stage === 'completed') && (
        <div className="rounded-xl border border-ink/10 bg-white p-6">
          <p className="mb-4 text-sm font-medium text-ink">{file?.name}</p>

          <div className="space-y-3">
            {STAGES.map((s, i) => {
              const isActive = i === stageIndex
              const isDone = i < stageIndex || stage === 'completed'
              return (
                <div key={s} className="flex items-center gap-3">
                  {isDone ? (
                    <CheckCircle className="h-5 w-5 text-lavender" />
                  ) : isActive ? (
                    <Loader2 className="h-5 w-5 animate-spin text-lavender" />
                  ) : (
                    <div className="h-5 w-5 rounded-full border-2 border-ink/10" />
                  )}
                  <span className={`text-sm capitalize ${isActive ? 'font-medium text-ink' : isDone ? 'text-ink/60' : 'text-ink/30'}`}>
                    {s === 'processing' ? 'OCR & Chunking' : s}
                  </span>
                </div>
              )
            })}
          </div>

          {/* Progress bar */}
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-ink/5">
            <div
              className="h-full rounded-full bg-lavender transition-all duration-500"
              style={{ width: `${stage === 'completed' ? 100 : stage === 'processing' ? 60 : 30}%` }}
            />
          </div>

          {stage === 'completed' && lowConfidencePages > 0 && (
            <p className="mt-4 rounded-lg bg-peach/15 px-3 py-2 text-xs text-ink/70">
              {lowConfidencePages} page{lowConfidencePages === 1 ? '' : 's'} had uncertain OCR quality --
              answers citing those pages may be less reliable.
            </p>
          )}

          {stage === 'completed' && docId && (
            <button
              onClick={() => navigate(`/chat/${docId}`)}
              className="mt-4 w-full rounded-lg bg-ink py-2 text-sm font-medium text-ivory hover:bg-ink/90"
            >
              Start chatting
            </button>
          )}
        </div>
      )}

      {stage === 'failed' && (
        <div className="rounded-xl border border-peach/40 bg-peach/10 p-6 text-center">
          <XCircle className="mx-auto h-10 w-10 text-peach" />
          <p className="mt-2 text-sm font-medium text-ink">{error}</p>
          <button
            onClick={() => { setStage('idle'); setFile(null); setError('') }}
            className="mt-3 rounded-lg bg-ink px-4 py-1.5 text-sm font-medium text-ivory hover:bg-ink/90"
          >
            Try again
          </button>
        </div>
      )}

      {error && stage === 'idle' && (
        <p className="mt-3 text-center text-sm text-peach">{error}</p>
      )}
    </div>
  )
}
