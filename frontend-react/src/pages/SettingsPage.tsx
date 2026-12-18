import { Save } from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../lib/auth'

const LEVELS = ['beginner', 'intermediate', 'advanced'] as const

export function SettingsPage() {
  const { user } = useAuth()
  const [level, setLevel] = useState<string>(() => localStorage.getItem('learning_level') || 'intermediate')
  const [voiceEnabled, setVoiceEnabled] = useState(() => localStorage.getItem('voice_enabled') !== 'false')
  const [voiceSpeed, setVoiceSpeed] = useState(() => Number(localStorage.getItem('voice_speed') || '1'))
  const [saved, setSaved] = useState(false)

  function handleSave() {
    localStorage.setItem('learning_level', level)
    localStorage.setItem('voice_enabled', String(voiceEnabled))
    localStorage.setItem('voice_speed', String(voiceSpeed))
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  return (
    <div className="mx-auto max-w-lg p-6">
      <h1 className="mb-6 text-xl font-bold text-slate-800">Settings</h1>

      <div className="space-y-6 rounded-xl border border-slate-200 bg-white p-6">
        {/* Profile */}
        <section>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Profile</h2>
          <div className="rounded-lg bg-slate-50 px-4 py-3">
            <p className="text-sm font-medium text-slate-700">{user?.email}</p>
            <p className="text-xs capitalize text-slate-400">{user?.role} account</p>
          </div>
        </section>

        {/* Learning Level */}
        <section>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Learning Level</h2>
          <div className="flex gap-2">
            {LEVELS.map(l => (
              <button
                key={l}
                onClick={() => setLevel(l)}
                className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium capitalize transition ${
                  level === l
                    ? 'bg-indigo-500 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {l}
              </button>
            ))}
          </div>
        </section>

        {/* Voice Preferences */}
        <section>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Voice</h2>
          <div className="space-y-3">
            <label className="flex items-center justify-between">
              <span className="text-sm text-slate-700">Enable voice responses</span>
              <button
                role="switch"
                aria-checked={voiceEnabled}
                onClick={() => setVoiceEnabled(!voiceEnabled)}
                className={`relative h-6 w-11 rounded-full transition ${voiceEnabled ? 'bg-indigo-500' : 'bg-slate-300'}`}
              >
                <span
                  className={`absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white shadow transition ${voiceEnabled ? 'translate-x-5' : ''}`}
                />
              </button>
            </label>

            {voiceEnabled && (
              <div>
                <label className="mb-1 block text-sm text-slate-700">
                  Speed: {voiceSpeed}x
                </label>
                <input
                  type="range"
                  min="0.5"
                  max="2"
                  step="0.25"
                  value={voiceSpeed}
                  onChange={e => setVoiceSpeed(Number(e.target.value))}
                  className="w-full accent-indigo-500"
                />
              </div>
            )}
          </div>
        </section>

        <button
          onClick={handleSave}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-500 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-600"
        >
          <Save className="h-4 w-4" />
          {saved ? 'Saved!' : 'Save preferences'}
        </button>
      </div>
    </div>
  )
}
