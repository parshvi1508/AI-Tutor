import { createContext, useContext } from 'react'
import type { Textbook } from '../../lib/types'

export interface LibraryState {
  textbooks: Textbook[]
  status: 'loading' | 'error' | 'ready'
  refresh: () => Promise<void>
  remove: (id: string) => Promise<void>
}

export const LibraryContext = createContext<LibraryState | null>(null)

export function useLibrary(): LibraryState {
  const ctx = useContext(LibraryContext)
  if (!ctx) throw new Error('useLibrary must be used within LibraryProvider')
  return ctx
}

export const isWorking = (t: Textbook) => t.status === 'pending' || t.status === 'processing'
export const displayTitle = (filename: string) => filename.replace(/\.(pdf|jpe?g|png|tiff?)$/i, '').replace(/[_-]+/g, ' ').trim()
