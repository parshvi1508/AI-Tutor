import type { Heading } from '../../lib/types'

export interface Outline {
  status: 'loading' | 'ready' | 'unavailable'
  headings: Heading[]
}

/** Chapters and sections found in the textbook. Selecting one opens its page. */
export function OutlinePanel({
  outline,
  activePage,
  onPage,
}: {
  outline: Outline
  activePage: number | null
  onPage: (page: number) => void
}) {
  const { status, headings } = outline
  return (
    <nav aria-label="Chapters" className="flex h-full flex-col">
      <h2 className="px-5 pb-3 pt-5 font-semibold">Chapters</h2>
      {status === 'loading' && <p className="px-5 text-sm text-muted">Loading chapters</p>}
      {status !== 'loading' && headings.length === 0 && (
        <p className="px-5 text-sm leading-relaxed text-muted">
          No chapter headings were found in this document. You can still ask about anything in it.
        </p>
      )}
      <ol className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {headings.map((h) => (
          <li key={h.block_id}>
            <button
              type="button"
              onClick={() => onPage(h.page_number)}
              aria-current={activePage === h.page_number ? 'location' : undefined}
              className="flex w-full items-baseline gap-3 rounded-lg px-2 py-2 text-left text-sm leading-snug transition duration-150 hover:bg-ink/5 aria-[current]:bg-mint"
            >
              <span className="min-w-0 flex-1 wrap-anywhere">{h.title}</span>
              <span className="font-mono text-xs text-muted">{h.page_number}</span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  )
}
