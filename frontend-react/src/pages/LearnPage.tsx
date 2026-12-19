import { GraduationCap } from 'lucide-react'
import { Navigate } from 'react-router-dom'
import { ButtonLink } from '../components/ui/Button'
import { EmptyState, Notice, PageSpinner } from '../components/ui/Feedback'
import { loadConversation } from '../features/chat/conversations'
import { isWorking, useLibrary } from '../features/library/library-context'

/** "AI Tutor" in the menu: opens the textbook the student used last. */
export function LearnPage() {
  const { textbooks, status, refresh } = useLibrary()
  const lastUsed = (id: string) => loadConversation(id)?.updatedAt ?? 0
  const latest = textbooks
    .filter((t) => t.status === 'completed')
    .reduce<string | null>((best, t) => (best && lastUsed(best) >= lastUsed(t.document_id) ? best : t.document_id), null)

  if (latest) return <Navigate to={`/chat/${latest}`} replace />
  if (status === 'loading') return <PageSpinner />
  const working = textbooks.find(isWorking)
  return (
    <div className="mx-auto max-w-lg p-6 pt-16">
      {status === 'error' ? (
        <Notice onRetry={() => void refresh()}>Your library could not be loaded.</Notice>
      ) : (
        <EmptyState
          icon={GraduationCap}
          title={working ? 'Your textbook is almost ready' : 'Your tutor needs a textbook'}
          action={
            <ButtonLink to={working ? `/upload?document=${working.document_id}` : '/upload'}>
              {working ? 'See progress' : 'Add a textbook'}
            </ButtonLink>
          }
        >
          {working ? 'You can ask questions as soon as it has been read.' : 'Every answer is based on a book you choose, so start by adding one.'}
        </EmptyState>
      )}
    </div>
  )
}
