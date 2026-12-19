import { VideoBackdrop } from '../../components/ui/VideoBackdrop'
import type { Heading } from '../../lib/types'

const GENERAL = [
  'What are the main ideas in this textbook?',
  'Define the most important terms with examples.',
  'Ask me three practice questions.',
]

function suggestions(headings: Heading[]): string[] {
  const [first, second, third] = headings.map((h) => h.title)
  if (!first) return GENERAL
  return [
    `Explain "${first}" in simple terms.`,
    second ? `Give me an example from "${second}".` : `Give me an example from "${first}".`,
    `Ask me three practice questions on "${third ?? second ?? first}".`,
  ]
}

/** Start of a new conversation: what to do, and three real questions to click. */
export function Welcome({ headings, onAsk }: { headings: Heading[]; onAsk: (question: string) => void }) {
  return (
    <div className="animate-enter space-y-5">
      <div className="relative isolate flex min-h-56 flex-col justify-end overflow-hidden rounded-3xl bg-ink p-6 text-ivory sm:min-h-72 sm:p-8">
        <VideoBackdrop scene="workspace" className="-z-20" />
        <div aria-hidden className="absolute inset-0 -z-10 bg-linear-to-t from-ink via-ink/55 to-transparent" />
        <h2 className="font-display text-3xl sm:text-4xl">What are we exploring today?</h2>
        <p className="mt-2 max-w-md text-ivory/90">
          Type or speak a question. Every answer comes from your textbook and shows the page it used.
        </p>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold">Try one of these</h3>
        <ul className="grid gap-2 sm:grid-cols-3">
          {suggestions(headings).map((question) => (
            <li key={question}>
              <button
                type="button"
                onClick={() => onAsk(question)}
                className="size-full rounded-xl border border-line bg-paper p-4 text-left text-sm leading-relaxed transition duration-200 hover:-translate-y-0.5 hover:border-violet hover:shadow-card"
              >
                {question}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
