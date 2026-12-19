import { FileText, Loader2, MessageSquare } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import type { Document } from '../lib/types'

const STATUS_BADGE: Record<string, { color: string; label: string }> = {
  completed: { color: 'bg-mint/60 text-ink', label: 'Ready' },
  processing: { color: 'bg-lavender/30 text-ink', label: 'Processing' },
  pending: { color: 'bg-ivory/20 text-ivory/60', label: 'Pending' },
  failed: { color: 'bg-peach/40 text-ink', label: 'Failed' },
}

export function Sidebar() {
  const [docs, setDocs] = useState<Document[]>([])
  const [loading, setLoading] = useState(true)
  const location = useLocation()
  const { documentId } = useParams()

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const res = await api.listDocuments()
        if (!cancelled) setDocs(res.documents)
      } catch {
        /* keep last known list; dashboard surfaces the error */
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    const hasActive = docs.some(d => d.status === 'processing' || d.status === 'pending')
    const id = hasActive ? setInterval(load, 4000) : undefined
    return () => {
      cancelled = true
      if (id) clearInterval(id)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname])

  return (
    <aside className="relative z-10 flex w-64 flex-col border-r border-ivory/10 bg-ink/70 backdrop-blur-md">
      <div className="flex items-center gap-2 border-b border-ivory/10 px-4 py-3">
        <img src="/assets/logo.png" alt="" className="h-7 w-7 rounded-full bg-ivory object-cover" />
        <h2 className="font-editorial text-xs uppercase tracking-[0.2em] text-ivory/70">Textbooks</h2>
      </div>

      <nav className="flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="h-5 w-5 animate-spin text-ivory/40" />
          </div>
        ) : docs.length === 0 ? (
          <div className="px-3 py-8 text-center">
            <FileText className="mx-auto h-8 w-8 text-ivory/20" />
            <p className="mt-2 text-sm text-ivory/40">No textbooks yet</p>
            <Link
              to="/upload"
              className="mt-2 inline-block text-sm font-medium text-lavender hover:text-peach"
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
                        ? 'bg-lavender/20 text-lavender'
                        : isChatReady
                          ? 'text-ivory/80 hover:bg-ivory/10'
                          : 'cursor-default text-ivory/30'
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
