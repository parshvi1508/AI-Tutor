import { ArrowLeft, BookOpen, FileWarning, ListTree, MessageSquarePlus } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ButtonLink, IconButton } from '../components/ui/Button'
import { EmptyState, Notice, PageSpinner } from '../components/ui/Feedback'
import { Composer } from '../features/chat/Composer'
import { MessageBubble } from '../features/chat/MessageBubble'
import { OutlinePanel, type Outline } from '../features/chat/OutlinePanel'
import { SourcePanel } from '../features/chat/SourcePanel'
import { useChat } from '../features/chat/useChat'
import { Welcome } from '../features/chat/Welcome'
import { displayTitle, useLibrary } from '../features/library/library-context'
import { api } from '../lib/api'
import type { Textbook } from '../lib/types'

function useOutline(documentId: string): Outline {
  const [outline, setOutline] = useState<Outline>({ status: 'loading', headings: [] })
  useEffect(() => {
    let cancelled = false
    api.documentOutline(documentId).then(
      (headings) => !cancelled && setOutline({ status: 'ready', headings }),
      () => !cancelled && setOutline({ status: 'unavailable', headings: [] }),
    )
    return () => {
      cancelled = true
    }
  }, [documentId])
  return outline
}

/** A column on wide screens, a drawer over the conversation on narrow ones. */
function SidePanel({ open, onClose, side, children }: { open: boolean; onClose: () => void; side: 'left' | 'right'; children: ReactNode }) {
  const column =
    side === 'left' ? 'lg:static lg:block lg:w-64 lg:border-r' : 'xl:static xl:block xl:w-[min(30vw,27rem)] xl:border-l'
  const wide = side === 'left' ? 'lg:hidden' : 'xl:hidden'
  return (
    <>
      {open && <button type="button" aria-label="Close panel" onClick={onClose} className={`fixed inset-0 z-30 bg-ink/40 ${wide}`} />}
      <aside
        onKeyDown={(e) => e.key === 'Escape' && onClose()}
        className={`z-40 shrink-0 border-line bg-ivory max-xl:shadow-lift lg:shadow-none ${column} ${
          open ? `fixed inset-y-0 w-[min(27rem,92vw)] ${side === 'left' ? 'left-0' : 'right-0 max-xl:animate-drawer'}` : 'hidden'
        }`}
      >
        {children}
      </aside>
    </>
  )
}

function Workspace({ textbook }: { textbook: Textbook }) {
  const id = textbook.document_id
  const [params] = useSearchParams()
  const { messages, busy, ask, stop, retry, clear } = useChat(id)
  const outline = useOutline(id)
  const [page, setPage] = useState<number | null>(null)
  const [panel, setPanel] = useState<'outline' | 'source' | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const content = useRef<HTMLDivElement>(null)
  const following = useRef(true)
  const lastTop = useRef(0)

  const [source, setSource] = useState<import('../features/chat/conversations').Message>()
  const openPage = useCallback((next: number, message?: import('../features/chat/conversations').Message) => {
    setSource(message)
    setPage(next)
    setPanel('source')
  }, [])
  const closePanel = useCallback(() => setPanel(null), [])

  const submit = useCallback(
    (question: string, mode?: import('../lib/types').TutorMode) => {
      following.current = true
      void ask(question, mode)
    },
    [ask],
  )
  const actions = useMemo(() => ({ onPage: openPage, onAsk: submit, onRetry: retry }), [openPage, submit, retry])
  const citations = source && messages.includes(source) ? source.citations ?? [] : []

  // Follow the answer as it grows, unless the student scrolled up to read.
  // Observing size, not messages, also covers Markdown that renders late.
  useEffect(() => {
    const box = scroller.current
    if (!box || !content.current) return
    const observer = new ResizeObserver(() => {
      if (following.current) box.scrollTop = box.scrollHeight
    })
    observer.observe(content.current)
    return () => observer.disconnect()
  }, [])

  return (
    <div className="flex h-full">
      <SidePanel side="left" open={panel === 'outline'} onClose={closePanel}>
        <OutlinePanel outline={outline} activePage={page} onPage={openPage} />
      </SidePanel>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-16 items-center gap-1 border-b border-line px-2 sm:px-4">
          <Link to="/" aria-label="Back to your library" className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl text-muted hover:bg-ink/6 lg:hidden">
            <ArrowLeft aria-hidden className="size-5" />
          </Link>
          <h1 title={textbook.filename} className="min-w-0 flex-1 truncate px-1 font-semibold">
            {displayTitle(textbook.filename)}
          </h1>
          {messages.length > 0 && (
            <IconButton label="New conversation" onClick={clear} disabled={busy}>
              <MessageSquarePlus aria-hidden className="size-5" />
            </IconButton>
          )}
          <IconButton label="Show chapters" onClick={() => setPanel('outline')} className="lg:hidden">
            <ListTree aria-hidden className="size-5" />
          </IconButton>
          <IconButton label="Show source" onClick={() => setPanel('source')} className="xl:hidden">
            <BookOpen aria-hidden className="size-5" />
          </IconButton>
        </header>

        <div
          ref={scroller}
          onScroll={(e) => {
            const box = e.currentTarget
            // Only moving up stops following: the answer can also grow between
            // a scroll and this event, which looks like being far from the end.
            if (box.scrollTop < lastTop.current) following.current = false
            if (box.scrollHeight - box.scrollTop - box.clientHeight < 80) following.current = true
            lastTop.current = box.scrollTop
          }}
          className="min-h-0 flex-1 overflow-y-auto"
        >
          <div ref={content} className="mx-auto max-w-3xl space-y-6 px-4 py-6">
            {messages.length === 0 && <Welcome headings={outline.headings} onAsk={submit} />}
            {messages.map((m, i) => (
              <MessageBubble key={m.id} message={m} isLast={i === messages.length - 1} actions={actions} />
            ))}
          </div>
        </div>
        <Composer busy={busy} startWithVoice={params.has('voice')} onAsk={submit} onStop={stop} />
      </div>

      <SidePanel side="right" open={panel === 'source'} onClose={closePanel}>
        <SourcePanel documentId={id} page={page} citations={citations} evidence={source && messages.includes(source) ? source.result?.evidence : undefined} onClose={closePanel} />
      </SidePanel>
    </div>
  )
}

export function ChatPage() {
  const { documentId = '' } = useParams()
  const { textbooks, status, refresh } = useLibrary()
  const textbook = textbooks.find((t) => t.document_id === documentId)

  if (textbook?.status === 'completed') return <Workspace key={documentId} textbook={textbook} />
  if (status === 'loading') return <PageSpinner label="Opening your textbook" />
  return (
    <div className="mx-auto max-w-lg p-6 pt-16">
      {status === 'error' ? (
        <Notice onRetry={() => void refresh()}>Your library could not be loaded.</Notice>
      ) : (
        <EmptyState
          icon={FileWarning}
          title={textbook ? 'This textbook is not ready yet' : 'Textbook not found'}
          action={<ButtonLink to="/">Go to your library</ButtonLink>}
        >
          {textbook ? 'You can start asking questions as soon as it has been read.' : 'It may have been deleted.'}
        </EmptyState>
      )}
    </div>
  )
}
