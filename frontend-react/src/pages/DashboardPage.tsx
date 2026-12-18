import { FileText, MessageSquare, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import type { Document } from '../lib/types'

const STATUS_STYLES: Record<string, string> = {
  completed: 'bg-green-100 text-green-700',
  processing: 'bg-yellow-100 text-yellow-700',
  pending: 'bg-slate-100 text-slate-500',
  failed: 'bg-red-100 text-red-600',
}

export function DashboardPage() {
  const [docs, setDocs] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    api.listDocuments()
      .then(res => setDocs(res.documents))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  async function handleDelete(id: string) {
    try {
      await api.deleteDocument(id)
      setDocs(prev => prev.filter(d => d.document_id !== id))
    } catch { /* ignore */ }
  }

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent" />
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-xl font-bold text-slate-800">Your Textbooks</h1>
        <Link
          to="/upload"
          className="flex items-center gap-1.5 rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-600"
        >
          <Plus className="h-4 w-4" />
          Upload
        </Link>
      </div>

      {docs.length === 0 ? (
        <div className="rounded-xl border-2 border-dashed border-slate-300 py-16 text-center">
          <FileText className="mx-auto h-12 w-12 text-slate-300" />
          <h2 className="mt-3 text-lg font-medium text-slate-600">No textbooks uploaded</h2>
          <p className="mt-1 text-sm text-slate-400">Upload a PDF textbook to start learning</p>
          <Link
            to="/upload"
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-600"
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
              className="flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:shadow-md"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50">
                <FileText className="h-5 w-5 text-indigo-500" />
              </div>

              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-slate-800">{doc.filename}</p>
                <div className="mt-1 flex items-center gap-3 text-xs text-slate-400">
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
                    className="flex items-center gap-1 rounded-lg bg-indigo-50 px-3 py-1.5 text-sm font-medium text-indigo-600 transition hover:bg-indigo-100"
                  >
                    <MessageSquare className="h-4 w-4" />
                    Chat
                  </button>
                )}
                <button
                  onClick={() => handleDelete(doc.document_id)}
                  className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-red-500"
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
