import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { api } from './api'
import type { AuthTokens, User } from './types'

interface AuthState {
  user: User | null
  tokens: AuthTokens | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [tokens, setTokens] = useState<AuthTokens | null>(() => {
    const raw = localStorage.getItem('auth')
    return raw ? JSON.parse(raw) : null
  })
  const [loading, setLoading] = useState(!!tokens)

  useEffect(() => {
    if (!tokens) return
    api.me()
      .then((u) => setUser(u as User))
      .catch(() => {
        localStorage.removeItem('auth')
        setTokens(null)
      })
      .finally(() => setLoading(false))
  }, [tokens])

  const login = useCallback(async (email: string, password: string) => {
    const res = (await api.login(email, password)) as AuthTokens
    localStorage.setItem('auth', JSON.stringify(res))
    setTokens(res)
    setLoading(true)
  }, [])

  const register = useCallback(async (email: string, password: string) => {
    const res = (await api.register(email, password)) as AuthTokens
    localStorage.setItem('auth', JSON.stringify(res))
    setTokens(res)
    setLoading(true)
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('auth')
    setTokens(null)
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, tokens, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
