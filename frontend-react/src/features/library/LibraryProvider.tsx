import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../../lib/api'
import type { Textbook } from '../../lib/types'
import { isWorking, LibraryContext, type LibraryState } from './library-context'
import { removeConversation } from '../chat/conversations'

const POLL_MS = 4000

/** One shared copy of the textbook list, polled only while something is processing. */
export function LibraryProvider({ children }: { children: ReactNode }) {
  const [textbooks, setTextbooks] = useState<Textbook[]>([])
  const [status, setStatus] = useState<LibraryState['status']>('loading')

  const refresh = useCallback(async () => {
    try {
      setTextbooks(await api.listDocuments())
      setStatus('ready')
    } catch {
      // Keep showing the last known list; only an initial failure is an error page.
      setStatus((current) => (current === 'ready' ? current : 'error'))
    }
  }, [])

  useEffect(() => {
    const initial = setTimeout(refresh, 0)
    return () => clearTimeout(initial)
  }, [refresh])

  const working = textbooks.some(isWorking)
  useEffect(() => {
    if (!working) return
    let timer: ReturnType<typeof setTimeout>
    // Chained timeouts, so a slow response never stacks overlapping polls.
    const poll = () => {
      timer = setTimeout(async () => {
        await refresh()
        poll()
      }, POLL_MS)
    }
    poll()
    return () => clearTimeout(timer)
  }, [working, refresh])

  const value = useMemo<LibraryState>(
    () => ({
      textbooks,
      status,
      refresh,
      remove: async (id) => {
        await api.deleteDocument(id)
        removeConversation(id)
        setTextbooks((all) => all.filter((t) => t.document_id !== id))
      },
    }),
    [textbooks, status, refresh],
  )

  return <LibraryContext.Provider value={value}>{children}</LibraryContext.Provider>
}
