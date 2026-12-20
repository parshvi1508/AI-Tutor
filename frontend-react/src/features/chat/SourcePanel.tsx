import { ExternalLink, FileText, Loader2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { IconButton } from '../../components/ui/Button'
import { EmptyState, Notice } from '../../components/ui/Feedback'
import { api, ApiError } from '../../lib/api'
import type { Citation } from '../../lib/types'

function usePdfUrl(documentId: string, wanted: boolean) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [missing, setMissing] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!wanted) return
    let created: string | null = null
    let cancelled = false
    api.documentFile(documentId).then(
      (blob) => {
        if (cancelled) return
        created = URL.createObjectURL(blob)
        setUrl(created)
      },
      (err: Error) => {
        if (cancelled) return
        const gone = err instanceof ApiError && err.status === 404
        setMissing(gone)
        setError(gone ? 'The original PDF is no longer stored, so this page cannot be shown.' : err.message)
      },
    )
    return () => {
      cancelled = true
      if (created) URL.revokeObjectURL(created)
    }
  }, [documentId, wanted, attempt])

  const retry = () => {
    setError('')
    setAttempt((n) => n + 1)
  }
  return { url, error, retry: missing ? undefined : retry }
}

/** The cited passage and the original PDF page it came from. */
export function SourcePanel({
  documentId,
  page,
  citations,
  evidence,
  onClose,
}: {
  documentId: string
  page: number | null
  citations: Citation[]
  evidence?: import('../../lib/types').AnswerSummary['evidence']
  onClose: () => void
}) {
  const [opened, setOpened] = useState(page !== null)
  if (page !== null && !opened) setOpened(true)
  const { url, error, retry } = usePdfUrl(documentId, opened)
  const passage = citations.find((c) => page !== null && c.page_numbers.includes(page))
  const excerpt = evidence?.find(item => passage ? item.chunk_id === passage.chunk_id : page !== null && item.source_pages.includes(page))
  const target = url && page !== null ? `${url}#page=${page}` : null

  return (
    <section aria-label="Textbook source" className="flex h-full flex-col">
      <header className="flex items-center gap-1 px-5 pb-2 pt-4">
        <h2 className="flex-1 font-semibold">{page === null ? 'Source' : `Page ${page}`}</h2>
        {target && (
          <a
            href={target}
            target="_blank"
            rel="noreferrer"
            aria-label={`Open page ${page} in a new tab`}
            title="Open in a new tab"
            className="inline-flex size-10 items-center justify-center rounded-xl text-muted hover:bg-ink/6 hover:text-ink"
          >
            <ExternalLink aria-hidden className="size-4.5" />
          </a>
        )}
        <IconButton label="Close source" onClick={onClose} className="xl:hidden">
          <X aria-hidden className="size-5" />
        </IconButton>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-3 px-4 pb-4">
        {page === null ? (
          <EmptyState icon={FileText} title="See where answers come from">
            Select a page number in an answer, or a chapter, to open that page here.
          </EmptyState>
        ) : (
          <>
            {excerpt && <p className="text-sm">{[...new Set([excerpt.chapter, excerpt.parent_heading])].filter(Boolean).join(' · ')}</p>}
            {page !== null && excerpt?.low_ocr_pages.includes(page) &&
              <p className="rounded-lg bg-peach/25 p-2 text-sm">Low OCR confidence on page {page}. Check the scan below.</p>}
            {(excerpt || passage?.relevant_text) && (
              <blockquote className="max-h-44 shrink-0 overflow-y-auto rounded-xl bg-mint p-4 font-reading text-sm leading-relaxed">
                {excerpt?.content ?? passage?.relevant_text}
              </blockquote>
            )}
            {error && <Notice onRetry={retry}>{error}</Notice>}
            {!error && !target && (
              <p role="status" className="flex items-center gap-2 text-sm text-muted">
                <Loader2 aria-hidden className="size-4 animate-spin" /> Opening your textbook
              </p>
            )}
            {target && (
              // Keyed by page: browsers ignore a #page change on a loaded PDF.
              <iframe key={page} src={target} title={`Textbook page ${page}`} className="min-h-0 w-full flex-1 rounded-xl border border-line bg-paper" />
            )}
          </>
        )}
      </div>
    </section>
  )
}
