import { FileText, MessageSquare, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import type { Document } from '../lib/types'

const STATUS_STYLES: Record<string, string> = {
  completed: 'bg-mint text-ink',
  processing: 'bg-lavender/30 text-ink',
  pending: 'bg-ink/10 text-ink/50',
  failed: 'bg-peach/40 text-ink',
}

export function DashboardPage() {
  const [docs, setDocs] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function refresh() {
    try {
      const res = await api.listDocuments()
      setDocs(res.documents)
      setError('')
    } catch {
      setError('Could not load your textbooks. Check your connection and retry.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  // Keep processing/pending docs fresh without stacking overlapping requests.
  useEffect(() => {
    const hasActive = docs.some(d => d.status === 'processing' || d.status === 'pending')
    if (!hasActive) return
    let cancelled = false
    const id = setInterval(() => {
      if (!cancelled) refresh()
    }, 4000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [docs])

  async function handleDelete(id: string) {
    if (!window.confirm('Delete this textbook? This cannot be undone.')) return
    try {
      await api.deleteDocument(id)
      setDocs(prev => prev.filter(d => d.document_id !== id))
    } catch {
      setError('Delete failed. Try again.')
    }
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-lavender border-t-transparent" />
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl p-6 font-jakarta">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="font-display text-2xl italic text-ink">Your Textbooks</h1>
        {error && <p className="text-sm text-peach">{error}</p>}
        <Link
          to="/upload"
          className="flex items-center gap-1.5 rounded-lg bg-ink px-4 py-2 text-sm font-medium text-ivory transition hover:bg-ink/90"
        >
          <Plus className="h-4 w-4" />
          Upload
        </Link>
      </div>

      {docs.length === 0 ? (
        <div className="rounded-xl border-2 border-dashed border-ink/15 py-16 text-center">
          <FileText className="mx-auto h-12 w-12 text-ink/20" />
          <h2 className="mt-3 text-lg font-medium text-ink/70">No textbooks uploaded</h2>
          <p className="mt-1 text-sm text-ink/40">Upload a PDF textbook to start learning</p>
          <Link
            to="/upload"
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-ink px-4 py-2 text-sm font-medium text-ivory hover:bg-ink/90"
          >
            <Plus className="h-4 w-4" />
            Upload your first textbook
          </Link>
        </div>
      ) : (
        <div className="grid gap-3">
          {docs.map(doc => (
            <div
              key={doc.document_id}
              className="flex items-center gap-4 rounded-xl border border-ink/10 bg-white p-4 shadow-sm transition hover:shadow-md"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-lavender/15">
                <FileText className="h-5 w-5 text-lavender" />
              </div>

              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-ink">{doc.filename}</p>
                <div className="mt-1 flex items-center gap-3 text-xs text-ink/40">
                  <span className={`rounded-full px-2 py-0.5 font-medium ${STATUS_STYLES[doc.status] || STATUS_STYLES.pending}`}>
                    {doc.status}
                  </span>
                  {doc.total_pages && <span>{doc.total_pages} pages</span>}
                  <span>{new Date(doc.created_at).toLocaleDateString()}</span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {doc.status === 'completed' && (
                  <button
                    onClick={() => navigate(`/chat/${doc.document_id}`)}
                    className="flex items-center gap-1 rounded-lg bg-lavender/15 px-3 py-1.5 text-sm font-medium text-ink transition hover:bg-lavender/30"
                  >
                    <MessageSquare className="h-4 w-4" />
                    Chat
                  </button>
                )}
                <button
                  onClick={() => handleDelete(doc.document_id)}
                  className="rounded-lg p-1.5 text-ink/30 transition hover:bg-peach/20 hover:text-peach"
                  title="Delete"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
