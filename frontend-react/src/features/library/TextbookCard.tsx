import { AlertTriangle, ArrowRight, BookOpen, Loader2, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { ButtonLink, IconButton } from '../../components/ui/Button'
import { ConfirmDialog } from '../../components/ui/Dialog'
import type { DocumentState, Textbook } from '../../lib/types'
import { displayTitle, isWorking, useLibrary } from './library-context'

const STATUS: Record<DocumentState, { label: string; look: string }> = {
  pending: { label: 'Waiting to start', look: 'bg-ink/8' },
  processing: { label: 'Reading pages', look: 'bg-lavender/35' },
  completed: { label: 'Ready', look: 'bg-mint' },
  failed: { label: 'Could not be read', look: 'bg-peach/40' },
}

function StatusBadge({ status }: { status: DocumentState }) {
  const { label, look } = STATUS[status]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${look}`}>
      {(status === 'pending' || status === 'processing') && <Loader2 aria-hidden className="size-3 animate-spin" />}
      {status === 'failed' && <AlertTriangle aria-hidden className="size-3" />}
      {label}
    </span>
  )
}

export function TextbookCard({ textbook }: { textbook: Textbook }) {
  const { remove } = useLibrary()
  const [confirming, setConfirming] = useState(false)
  const { document_id: id, filename, status, total_pages: pages, created_at: created } = textbook
  const title = displayTitle(filename)
  const added = new Date(created).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

  return (
    <article className="flex min-w-0 flex-col rounded-2xl border border-line bg-paper p-5 shadow-card transition duration-200 hover:shadow-lift">
      <div className="flex items-start justify-between gap-2">
        <StatusBadge status={status} />
        <IconButton label={`Delete ${title}`} onClick={() => setConfirming(true)} className="-mr-2 -mt-2">
          <Trash2 aria-hidden className="size-4" />
        </IconButton>
      </div>
      <h3 title={filename} className="mt-3 line-clamp-2 text-lg font-semibold leading-snug wrap-anywhere">
        {title}
      </h3>
      <p className="mb-5 mt-1 text-sm text-muted">
        {pages ? `${pages} ${pages === 1 ? 'page' : 'pages'}, added ${added}` : `Added ${added}`}
      </p>
      <div className="mt-auto">
        {status === 'completed' && (
          <ButtonLink to={`/chat/${id}`} className="w-full">
            <BookOpen aria-hidden className="size-4" /> Ask questions
          </ButtonLink>
        )}
        {status === 'failed' && (
          <ButtonLink to="/upload" variant="secondary" className="w-full">
            Upload it again
          </ButtonLink>
        )}
        {isWorking(textbook) && (
          <ButtonLink to={`/upload?document=${id}`} variant="secondary" className="w-full">
            See progress <ArrowRight aria-hidden className="size-4" />
          </ButtonLink>
        )}
      </div>
      {confirming && (
        <ConfirmDialog
          title="Delete this textbook?"
          confirmLabel="Delete textbook"
          onConfirm={() => remove(id)}
          onClose={() => setConfirming(false)}
        >
          “{title}” and your conversations about it will be permanently removed.
        </ConfirmDialog>
      )}
    </article>
  )
}
