import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../../lib/api'
import type { DocumentStatus } from '../../lib/types'
import { useLibrary } from './library-context'

const MAX_BYTES = 100 * 1024 * 1024
const POLL_MS = 1500
const SAMPLE_URL = '/sample/intro-to-algorithms.pdf'

export function checkDocument(file: File): string | null {
  if (!/\.(pdf|jpe?g|png|tiff?)$/i.test(file.name)) return 'Choose a PDF, JPG, JPEG, PNG or TIFF file.'
  if (file.size === 0) return 'That file is empty. Choose another file.'
  if (file.size > MAX_BYTES) return 'That file is over 100 MB. Choose a smaller file, or split it into parts.'
  return null
}

export async function checkSignature(file: File): Promise<void> {
  const header = String.fromCharCode(...new Uint8Array(await file.slice(0, 8).arrayBuffer()))
  const extension = file.name.split('.').pop()?.toLowerCase()
  const matches = extension === 'pdf' ? header.startsWith('%PDF-')
    : extension === 'png' ? header === '\x89PNG\r\n\x1a\n'
    : extension === 'jpg' || extension === 'jpeg' ? header.startsWith('\xff\xd8\xff')
    : header.startsWith('II*\0') || header.startsWith('MM\0*')
  const problem = checkDocument(file)
  if (problem || !matches) throw new Error(problem ?? 'The file contents do not match the extension.')
}

/** Upload, then live processing status. The document id lives in the URL, so
 * a reload or a link from the library resumes watching the same textbook. */
export function useUpload() {
  const [params, setParams] = useSearchParams()
  const documentId = params.get('document')
  const { refresh } = useLibrary()
  const [uploading, setUploading] = useState<number | null>(null)
  const [status, setStatus] = useState<DocumentStatus | null>(null)
  const [error, setError] = useState('')
  const [reconnecting, setReconnecting] = useState(false)

  const upload = useCallback(
    async (file: File) => {
      setError('')
      setStatus(null)
      setUploading(0)
      try {
        await checkSignature(file)
        const { document_id } = await api.uploadDocument(file, setUploading)
        void refresh()
        setParams({ document: document_id }, { replace: true })
      } catch (err) {
        setError(err instanceof Error ? err.message : 'The upload failed.')
      } finally {
        setUploading(null)
      }
    },
    [refresh, setParams],
  )

  const uploadSample = useCallback(async () => {
    setUploading(0)
    try {
      const res = await fetch(SAMPLE_URL)
      if (!res.ok) throw new Error(`Sample request failed: ${res.status}`)
      await upload(new File([await res.blob()], 'Introduction to Algorithms (sample).pdf', { type: 'application/pdf' }))
    } catch {
      setUploading(null)
      setError('The sample textbook could not be loaded. Try uploading your own document.')
    }
  }, [upload])

  useEffect(() => {
    if (!documentId) return
    let timer: ReturnType<typeof setTimeout>
    let cancelled = false
    async function poll() {
      try {
        const next = await api.documentStatus(documentId!)
        if (cancelled) return
        setStatus(next)
        setReconnecting(false)
        if (next.status === 'completed' || next.status === 'failed') return void refresh()
      } catch (err) {
        if (cancelled) return
        if (err instanceof ApiError && (err.status === 404 || err.status === 403)) {
          setError('That textbook no longer exists.')
          setParams({}, { replace: true })
          return
        }
        // The job runs on the server whether or not this page can see it.
        setReconnecting(true)
      }
      timer = setTimeout(poll, POLL_MS)
    }
    void poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [documentId, refresh, setParams])

  const reset = () => {
    setError('')
    setStatus(null)
    setParams({}, { replace: true })
  }

  return { documentId, uploading, status, error, setError, reconnecting, upload, uploadSample, reset }
}
