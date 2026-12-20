import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { clearConversations } from '../features/chat/conversations'
import { api, ApiError, AUTH_EXPIRED_EVENT, readTokens, writeTokens } from './api'
import { AuthContext, type AuthState } from './auth-context'
import type { AuthTokens, User } from './types'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<AuthState['status']>(() => (readTokens() ? 'checking' : 'ready'))

  const signOut = useCallback(() => {
    writeTokens(null)
    setUser(null)
    setStatus('ready')
  }, [])

  const loadUser = useCallback(async () => {
    try {
      setUser(await api.me())
      setStatus('ready')
    } catch (err) {
      // Only a rejected token ends the session. A sleeping or unreachable
      // server must not sign the student out.
      if (err instanceof ApiError && (err.status === 401 || err.status === 404)) signOut()
      else setStatus('offline')
    }
  }, [signOut])

  useEffect(() => {
    const initial = readTokens() ? setTimeout(loadUser, 0) : undefined
    window.addEventListener(AUTH_EXPIRED_EVENT, signOut)
    return () => {
      clearTimeout(initial)
      window.removeEventListener(AUTH_EXPIRED_EVENT, signOut)
    }
  }, [loadUser, signOut])

  const value = useMemo<AuthState>(() => {
    const signIn = async (request: Promise<AuthTokens>) => {
      writeTokens(await request)
      await loadUser()
    }
    return {
      user,
      status,
      login: (email, password) => signIn(api.login(email, password)),
      register: (email, password, acceptedTerms) => signIn(api.register(email, password, acceptedTerms)),
      logout: () => {
        clearConversations()
        signOut()
      },
      retry: () => {
        setStatus('checking')
        void loadUser()
      },
    }
  }, [user, status, loadUser, signOut])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
