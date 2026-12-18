import type { Citation } from '../lib/types'

export function CitationChip({ citation, onClick }: { citation: Citation; onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      title={citation.relevant_text}
      className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-600 transition hover:bg-indigo-100"
    >
      Page {citation.page_numbers.join(', ')}
    </button>
  )
}
