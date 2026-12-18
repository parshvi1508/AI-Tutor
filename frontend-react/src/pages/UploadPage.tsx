import { CheckCircle, FileUp, Loader2, Upload, XCircle } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'

type UploadStage = 'idle' | 'uploading' | 'processing' | 'completed' | 'failed'

const STAGES = ['uploading', 'processing', 'completed'] as const

export function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [stage, setStage] = useState<UploadStage>('idle')
  const [docId, setDocId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [dragActive, setDragActive] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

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

    try {
      const res = await api.uploadDocument(file)
      setDocId(res.document_id)
      setStage('processing')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
      setStage('failed')
    }
  }

  useEffect(() => {
    if (stage !== 'processing' || !docId) return
    const interval = setInterval(async () => {
      try {
        const status = await api.documentStatus(docId)
        if (status.status === 'completed') {
          setStage('completed')
          clearInterval(interval)
        } else if (status.status === 'failed') {
          setError(status.error_message || 'Processing failed')
          setStage('failed')
          clearInterval(interval)
        }
      } catch { /* ignore polling errors */ }
    }, 2000)
    return () => clearInterval(interval)
  }, [stage, docId])

  const stageIndex = STAGES.indexOf(stage as typeof STAGES[number])

  return (
    <div className="mx-auto max-w-xl p-6">
      <h1 className="mb-6 text-xl font-bold text-slate-800">Upload Textbook</h1>

      {stage === 'idle' && (
        <>
          <div
            onDragOver={e => { e.preventDefault(); setDragActive(true) }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-12 text-center transition ${
              dragActive
                ? 'border-indigo-500 bg-indigo-50'
                : 'border-slate-300 hover:border-indigo-400 hover:bg-slate-50'
            }`}
          >
            <FileUp className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-3 text-sm font-medium text-slate-600">
              Drag & drop a PDF here, or click to browse
            </p>
            <p className="mt-1 text-xs text-slate-400">Max 100MB</p>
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
            <div className="mt-4 flex items-center justify-between rounded-lg border border-slate-200 bg-white p-3">
              <div className="flex items-center gap-2">
                <Upload className="h-4 w-4 text-indigo-500" />
                <span className="text-sm font-medium text-slate-700">{file.name}</span>
                <span className="text-xs text-slate-400">
                  ({(file.size / 1024 / 1024).toFixed(1)} MB)
                </span>
              </div>
              <button
                onClick={handleUpload}
                className="rounded-lg bg-indigo-500 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-600"
              >
                Upload
              </button>
            </div>
          )}
        </>
      )}

      {(stage === 'uploading' || stage === 'processing' || stage === 'completed') && (
        <div className="rounded-xl border border-slate-200 bg-white p-6">
          <p className="mb-4 text-sm font-medium text-slate-700">{file?.name}</p>

          <div className="space-y-3">
            {STAGES.map((s, i) => {
              const isActive = i === stageIndex
              const isDone = i < stageIndex || stage === 'completed'
              return (
                <div key={s} className="flex items-center gap-3">
                  {isDone ? (
                    <CheckCircle className="h-5 w-5 text-green-500" />
                  ) : isActive ? (
                    <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
                  ) : (
                    <div className="h-5 w-5 rounded-full border-2 border-slate-200" />
                  )}
                  <span className={`text-sm capitalize ${isActive ? 'font-medium text-indigo-600' : isDone ? 'text-green-600' : 'text-slate-400'}`}>
                    {s === 'processing' ? 'OCR & Chunking' : s}
                  </span>
                </div>
              )
            })}
          </div>

          {/* Progress bar */}
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-indigo-500 transition-all duration-500"
              style={{ width: `${stage === 'completed' ? 100 : stage === 'processing' ? 60 : 30}%` }}
            />
          </div>

          {stage === 'completed' && docId && (
            <button
              onClick={() => navigate(`/chat/${docId}`)}
              className="mt-4 w-full rounded-lg bg-indigo-500 py-2 text-sm font-medium text-white hover:bg-indigo-600"
            >
              Start chatting
            </button>
          )}
        </div>
      )}

      {stage === 'failed' && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-center">
          <XCircle className="mx-auto h-10 w-10 text-red-400" />
          <p className="mt-2 text-sm font-medium text-red-600">{error}</p>
          <button
            onClick={() => { setStage('idle'); setFile(null); setError('') }}
            className="mt-3 rounded-lg bg-red-500 px-4 py-1.5 text-sm font-medium text-white hover:bg-red-600"
          >
            Try again
          </button>
        </div>
      )}

      {error && stage === 'idle' && (
        <p className="mt-3 text-center text-sm text-red-500">{error}</p>
      )}
    </div>
  )
}
