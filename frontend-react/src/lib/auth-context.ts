import { createContext, useContext } from 'react'
import type { User } from './types'

export interface AuthState {
  user: User | null
  /** `offline`: signed in, but the server could not be reached to confirm it. */
  status: 'checking' | 'offline' | 'ready'
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, acceptedTerms: boolean) => Promise<void>
  logout: () => void
  retry: () => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
