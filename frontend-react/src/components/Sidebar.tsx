import { BookOpen, FileText, Loader2, MessageSquare } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import type { Document } from '../lib/types'

const STATUS_BADGE: Record<string, { color: string; label: string }> = {
  completed: { color: 'bg-green-100 text-green-700', label: 'Ready' },
  processing: { color: 'bg-yellow-100 text-yellow-700', label: 'Processing' },
  pending: { color: 'bg-slate-100 text-slate-500', label: 'Pending' },
  failed: { color: 'bg-red-100 text-red-700', label: 'Failed' },
}

export function Sidebar() {
  const [docs, setDocs] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const location = useLocation()
  const { documentId } = useParams()

  useEffect(() => {
    api.listDocuments()
      .then(res => setDocs(res.documents))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [location.pathname])

  return (
    <aside className="flex w-64 flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
        <BookOpen className="h-5 w-5 text-indigo-500" />
        <h2 className="text-sm font-semibold text-slate-700">Textbooks</h2>
      </div>

      <nav className="flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
          </div>
        ) : docs.length === 0 ? (
          <div className="px-3 py-8 text-center">
            <FileText className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm text-slate-400">No textbooks yet</p>
            <Link
              to="/upload"
              className="mt-2 inline-block text-sm font-medium text-indigo-500 hover:text-indigo-600"
            >
              Upload one
            </Link>
          </div>
        ) : (
          <ul className="space-y-1">
            {docs.map(doc => {
              const badge = STATUS_BADGE[doc.status] || STATUS_BADGE.pending
              const isActive = documentId === doc.document_id
              const isChatReady = doc.status === 'completed'
              return (
                <li key={doc.document_id}>
                  <Link
                    to={isChatReady ? `/chat/${doc.document_id}` : '#'}
                    className={`flex items-start gap-2 rounded-lg px-3 py-2 text-sm transition ${
                      isActive
                        ? 'bg-indigo-50 text-indigo-700'
                        : isChatReady
                          ? 'text-slate-700 hover:bg-slate-50'
                          : 'cursor-default text-slate-400'
                    }`}
                  >
                    {isChatReady ? (
                      <MessageSquare className="mt-0.5 h-4 w-4 shrink-0" />
                    ) : (
                      <FileText className="mt-0.5 h-4 w-4 shrink-0" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium">{doc.filename}</p>
                      <span className={`mt-0.5 inline-block rounded-full px-1.5 py-0.5 text-xs ${badge.color}`}>
                        {badge.label}
                      </span>
                    </div>
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </nav>
    </aside>
  )
}
