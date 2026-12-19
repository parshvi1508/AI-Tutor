import type { Citation } from '../lib/types'

export function CitationChip({ citation, onClick }: { citation: Citation; onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      title={citation.relevant_text}
      className="inline-flex items-center gap-1 rounded-full border border-lavender/30 bg-lavender/10 px-2.5 py-1 text-xs font-medium text-ink/70 transition hover:bg-lavender/20"
    >
      Page {citation.page_numbers.join(', ')}
    </button>
  )
}
