import { LogOut } from 'lucide-react'
import { Legal } from '../components/Legal'
import { ConfirmDialog } from '../components/ui/Dialog'
import { api } from '../lib/api'
import { useState, useId, type ReactNode } from 'react'
import { Button } from '../components/ui/Button'
import { RadioCards, Switch, type Option } from '../components/ui/Choice'
import { VideoBackdrop } from '../components/ui/VideoBackdrop'
import { useAuth } from '../lib/auth-context'
import { savePreferences, usePreferences, type LearningLevel } from '../lib/preferences'

const LEVELS: Option<LearningLevel>[] = [
  { value: 'beginner', label: 'Beginner', hint: 'Simple words and everyday examples' },
  { value: 'intermediate', label: 'Intermediate', hint: 'Standard terms, basics assumed' },
  { value: 'advanced', label: 'Advanced', hint: 'Concise and technical' },
]

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-5 rounded-2xl border border-line bg-paper p-5 shadow-card sm:p-6">
      <h2 className="text-lg font-bold">{title}</h2>
      {children}
    </section>
  )
}

export function SettingsPage() {
  const { user, logout } = useAuth()
  const [confirm, setConfirm] = useState(false)
  const [checking, setChecking] = useState(false)
  const [health, setHealth] = useState('')
  async function checkServices() {
    setChecking(true)
    try {
      const { stt, tts, llm } = await api.diagnostics()
      setHealth(['Transcription ' + stt, 'Speech ' + tts, 'Tutor ' + llm].join(' · '))
    } catch {
      setHealth('Service check unavailable. Please retry.')
    } finally {
      setChecking(false)
    }
  }
  const { level, voice, speed, motion } = usePreferences()
  const speedId = useId()
  const joined = user && new Date(user.created_at).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })

  return (
    <div className="grid min-h-full lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1fr)]">
      <div className="relative min-h-56 overflow-hidden bg-lavender sm:min-h-72 lg:sticky lg:top-0 lg:h-dvh lg:min-h-0 lg:self-start">
        <VideoBackdrop scene="settings" className="object-[50%_30%]" />
      </div>
      <div className="mx-auto w-full max-w-2xl animate-enter space-y-5 px-4 py-8 sm:px-8 lg:py-12">
        <div className="pb-2">
          <h1 className="font-display text-4xl sm:text-5xl">Make ELYRA yours.</h1>
          <p className="mt-2 text-muted">Changes save as you make them, on this device.</p>
        </div>

        <Section title="Learning">
          <RadioCards
            legend="How should ELYRA explain things?"
            options={LEVELS}
            value={level}
            onChange={(next) => savePreferences({ level: next })}
          />
        </Section>

        <Section title="Voice and motion">
          <Switch
            label="Read answers aloud"
            hint="Shows a Listen button under each answer"
            checked={voice}
            onChange={(next) => savePreferences({ voice: next })}
          />
          {voice && (
            <div>
              <label htmlFor={speedId} className="flex justify-between text-sm font-semibold">
                Reading speed <span className="font-mono font-normal">{speed}x</span>
              </label>
              <input
                id={speedId}
                type="range"
                min={0.5}
                max={2}
                step={0.25}
                value={speed}
                onChange={(e) => savePreferences({ speed: Number(e.target.value) })}
                className="mt-2 w-full accent-violet"
              />
            </div>
          )}
          <Switch
            label="Background motion"
            hint="Turn off for still images and less data"
            checked={motion}
            onChange={(next) => savePreferences({ motion: next })}
          />
        </Section>

        <Section title="Service availability">
          <Button variant="secondary" loading={checking} onClick={checkServices}>Check tutor and voice services</Button>
          <p role="status" className="text-sm">{checking ? 'Checking services. Models may take a minute to load.' : health}</p>
        </Section>
        <Section title="Account">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="truncate font-semibold">{user?.email}</p>
              <p className="text-sm text-muted">Learning with ELYRA since {joined}</p>
            </div>
            <Button variant="secondary" onClick={logout}>
              <LogOut aria-hidden className="size-4" /> Sign out
            </Button>
          </div>
          <p className="text-sm text-muted">Signing out also clears your conversations from this device.</p>
          <Legal />
          <Button variant="secondary" onClick={() => setConfirm(true)}>Delete account</Button>
          {confirm && <ConfirmDialog title="Delete your account?" confirmLabel="Delete permanently"
            onClose={() => setConfirm(false)} onConfirm={async () => { await api.deleteAccount(); logout() }}>
            This permanently deletes your account and textbooks and clears conversations on this device.
          </ConfirmDialog>}
        </Section>
      </div>
    </div>
  )
}
