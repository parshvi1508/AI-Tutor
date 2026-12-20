import {
  ArrowRight,
  BookOpenCheck,
  FileUp,
  LibraryBig,
  MessageCircleQuestion,
  Mic,
  Plus,
  type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { ButtonLink } from '../components/ui/Button'
import { EmptyState, Notice, Skeleton } from '../components/ui/Feedback'
import { VideoBackdrop } from '../components/ui/VideoBackdrop'
import { loadConversation } from '../features/chat/conversations'
import { displayTitle, isWorking, useLibrary } from '../features/library/library-context'
import { TextbookCard } from '../features/library/TextbookCard'
import type { Textbook } from '../lib/types'

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: FileUp, title: 'Add a textbook', text: 'Upload a PDF or scanned image.' },
  { icon: MessageCircleQuestion, title: 'Ask a question', text: 'Type it, or say it out loud.' },
  { icon: BookOpenCheck, title: 'Check the page', text: 'Answers link to the pages they used.' },
]

interface Recent {
  textbook: Textbook
  question: string
  updatedAt: number
}

function recentConversations(ready: Textbook[]): Recent[] {
  return ready
    .flatMap((textbook) => {
      const saved = loadConversation(textbook.document_id)
      const question = saved?.messages.findLast((m) => m.role === 'user')?.text
      return saved && question ? [{ textbook, question, updatedAt: saved.updatedAt }] : []
    })
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .slice(0, 3)
}

function nextStep(ready?: Textbook, working?: Textbook) {
  if (ready) {
    return { to: `/chat/${ready.document_id}`, label: 'Ask a question', note: `Continue with ${displayTitle(ready.filename)}.` }
  }
  if (working) {
    return { to: `/upload?document=${working.document_id}`, label: 'See progress', note: `Reading ${displayTitle(working.filename)} now.` }
  }
  return { to: '/upload', label: 'Add your first textbook', note: 'Upload a PDF or image and ask it anything. Answers show the pages they used.' }
}

/** One obvious next step, chosen from what the student already has. */
function Hero({ ready, working }: { ready?: Textbook; working?: Textbook }) {
  const next = nextStep(ready, working)
  const quiet = 'border border-ivory/40 bg-ink/50! hover:bg-ink/75!'
  return (
    <section className="relative isolate flex min-h-80 flex-col justify-end overflow-hidden rounded-3xl bg-ink p-6 text-ivory sm:min-h-96 sm:p-10">
      <VideoBackdrop scene="dashboard" className="-z-20 object-[70%_center]" />
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-linear-to-t from-ink via-ink/60 to-ink/5 sm:bg-linear-to-r sm:from-ink/95 sm:via-ink/60 sm:to-transparent"
      />
      <h1 className="max-w-lg font-display text-4xl leading-[1.08] sm:text-5xl">Hello, ready to learn something new?</h1>
      <p className="mt-3 max-w-md text-ivory/90">{next.note}</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <ButtonLink to={next.to} variant="accent" size="lg">
          {next.label} <ArrowRight aria-hidden className="size-5" />
        </ButtonLink>
        {ready && (
          <>
            <ButtonLink to={`/chat/${ready.document_id}?voice`} size="lg" className={quiet}>
              <Mic aria-hidden className="size-5" /> Ask by voice
            </ButtonLink>
            <ButtonLink to="/upload" size="lg" className={quiet}>
              <Plus aria-hidden className="size-5" /> Add textbook
            </ButtonLink>
          </>
        )}
      </div>
    </section>
  )
}

function HowItWorks() {
  return (
    <section aria-labelledby="how">
      <h2 id="how" className="text-xl font-bold">
        How it works
      </h2>
      <ol className="mt-4 grid gap-6 sm:grid-cols-3">
        {STEPS.map(({ icon: Icon, title, text }, i) => (
          <li key={title} className="flex gap-4">
            <span aria-hidden className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-mint">
              <Icon className="size-6" strokeWidth={1.5} />
            </span>
            <div>
              <h3 className="font-semibold">
                {i + 1}. {title}
              </h3>
              <p className="text-sm text-muted">{text}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}

function Continue({ recent }: { recent: Recent[] }) {
  return (
    <section aria-labelledby="continue">
      <h2 id="continue" className="text-xl font-bold">
        Continue learning
      </h2>
      <ul className="mt-4 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-paper">
        {recent.map(({ textbook, question }) => (
          <li key={textbook.document_id}>
            <Link
              to={`/chat/${textbook.document_id}`}
              className="flex items-center gap-4 px-5 py-4 transition duration-150 hover:bg-mint/60"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate font-semibold">{question}</span>
                <span className="block truncate text-sm text-muted">{displayTitle(textbook.filename)}</span>
              </span>
              <ArrowRight aria-hidden className="size-5 shrink-0 text-muted" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Library() {
  const { textbooks, status } = useLibrary()
  if (status === 'loading') {
    return (
      <div role="status" aria-label="Loading your library" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <Skeleton className="h-52" />
        <Skeleton className="h-52" />
      </div>
    )
  }
  if (textbooks.length === 0) {
    return (
      <EmptyState icon={LibraryBig} title="Your library is empty" action={<ButtonLink to="/upload">Add a textbook</ButtonLink>}>
        Add a PDF or image, or use the sample textbook to see how ELYRA works.
      </EmptyState>
    )
  }
  return (
    <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {textbooks.map((t) => (
        <li key={t.document_id} className="grid min-w-0">
          <TextbookCard textbook={t} />
        </li>
      ))}
    </ul>
  )
}

export function DashboardPage() {
  const { textbooks, status, refresh } = useLibrary()
  const ready = textbooks.filter((t) => t.status === 'completed')
  const recent = recentConversations(ready)

  return (
    <div className="mx-auto max-w-6xl animate-enter space-y-10 p-4 pb-12 sm:p-8">
      {status === 'loading' ? (
        <Skeleton className="h-80 rounded-3xl sm:h-96" />
      ) : (
        <Hero ready={recent[0]?.textbook ?? ready[0]} working={textbooks.find(isWorking)} />
      )}
      {status === 'ready' && ready.length === 0 && <HowItWorks />}
      {recent.length > 0 && <Continue recent={recent} />}
      <section aria-labelledby="library" className="space-y-4">
        <h2 id="library" className="text-xl font-bold">
          Your library
        </h2>
        {status === 'error' ? (
          <Notice onRetry={() => void refresh()}>Your library could not be loaded. Your textbooks are safe.</Notice>
        ) : (
          <Library />
        )}
      </section>
    </div>
  )
}
