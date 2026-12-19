import { WifiOff } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../lib/auth-context'
import { Button } from './ui/Button'
import { EmptyState, PageSpinner } from './ui/Feedback'

const SLOW_MS = 4000

/** A sleeping server can take up to a minute to answer its first request, so
 * say what is happening instead of spinning silently. */
function Connecting() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="h-dvh">
      <PageSpinner label={slow ? 'Waking up the tutor. This can take up to a minute.' : 'Opening your library'} />
    </div>
  )
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, status, retry } = useAuth()
  if (status === 'checking') return <Connecting />
  if (status === 'offline') {
    return (
      <div className="mx-auto flex h-dvh max-w-lg flex-col justify-center p-6">
        <EmptyState icon={WifiOff} title="ELYRA is not responding" action={<Button onClick={retry}>Try again</Button>}>
          You are still signed in. Check your connection, or wait a moment and retry.
        </EmptyState>
      </div>
    )
  }
  return user ? children : <Navigate to="/login" replace />
}
