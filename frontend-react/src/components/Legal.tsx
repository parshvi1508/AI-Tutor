import { useState } from 'react'
import { api } from '../lib/api'

function Policy({ kind, label }: { kind: 'terms' | 'privacy'; label: string }) {
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  async function load() {
    if (busy || content) return
    setBusy(true)
    setError(false)
    try {
      const policy = await api.legal(kind)
      setContent(policy.content)
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  return <details onToggle={e => { if (e.currentTarget.open) void load() }}>
    <summary className="cursor-pointer text-violet">{label}</summary>
    <p role="status" className="py-2">{busy ? 'Loading…' : content}</p>
    {error && <button type="button" className="underline" onClick={load}>Could not load. Retry</button>}
  </details>
}

export function Legal() {
  return <div className="space-y-2 text-sm">
    <Policy kind="terms" label="Terms of Service" />
    <Policy kind="privacy" label="Privacy Policy" />
  </div>
}
