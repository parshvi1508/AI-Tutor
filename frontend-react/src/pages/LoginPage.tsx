import { Eye, EyeOff, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'

const HEADLINE_LINE_1 = ['Every', 'page', 'holds']
const HEADLINE_LINE_2_PREFIX = ['a']
const HEADLINE_EMPHASIS = 'new universe.'

const FLOATING_LABELS = [
  { text: 'READ', className: 'left-[6%] top-[22%]', delay: '1.1s' },
  { text: 'EXPLORE', className: 'right-[8%] top-[16%]', delay: '1.3s' },
  { text: 'DISCOVER', className: 'right-[14%] bottom-[20%]', delay: '1.5s' },
]

export function LoginPage() {
  const { user, loading: authLoading, login, register } = useAuth()
  const [isRegister, setIsRegister] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (authLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-ink">
        <Loader2 className="h-8 w-8 animate-spin text-lavender" />
      </div>
    )
  }

  if (user) return <Navigate to="/" replace />

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      if (isRegister) {
        await register(email, password)
      } else {
        await login(email, password)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="relative min-h-screen w-full overflow-hidden font-jakarta">
      {/* ── Full-bleed cinematic video background ── */}
      <video
        autoPlay
        muted
        loop
        playsInline
        poster="/assets/login%20assets%201%20book.png"
        className="fixed inset-0 -z-20 h-full w-full object-cover"
      >
        <source src="/assets/auth%20bg%20video%20hero%20section%20video.mp4" type="video/mp4" />
      </video>

      {/* light readability overlay only — the video stays the backdrop for the whole page */}
      <div className="fixed inset-0 -z-10 bg-gradient-to-b from-ink/55 via-ink/25 to-ink/55 sm:bg-gradient-to-br sm:from-ink/60 sm:via-ink/10 sm:to-ink/50" />

      {/* subtle grain */}
      <div
        className="pointer-events-none fixed inset-0 -z-10 opacity-[0.06] mix-blend-overlay"
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")",
        }}
      />

      {/* thin editorial grid lines */}
      <div
        className="pointer-events-none fixed inset-0 -z-10 opacity-[0.07]"
        style={{
          backgroundImage:
            'linear-gradient(to right, var(--color-mint) 1px, transparent 1px), linear-gradient(to bottom, var(--color-mint) 1px, transparent 1px)',
          backgroundSize: '64px 64px',
        }}
      />

      {/* floating tiny labels, kept off to the margins so the video reads clearly center-frame */}
      {FLOATING_LABELS.map((l) => (
        <span
          key={l.text}
          className={`anim-label anim-drift pointer-events-none fixed hidden font-editorial text-[11px] tracking-[0.25em] text-mint/70 lg:block ${l.className}`}
          style={{ animationDelay: l.delay, animationFillMode: 'both' }}
        >
          {l.text}
        </span>
      ))}

      {/* ── Content: hero copy kept to a narrow column on the left, panel on the right — both float over the full video, nothing boxes it in ── */}
      <div className="relative z-10 flex min-h-screen w-full flex-col justify-between gap-10 px-5 py-8 sm:px-8 sm:py-10 lg:flex-row lg:items-center lg:justify-between lg:gap-6 lg:px-16 lg:py-0">
        <div className="flex max-w-md flex-col gap-4 -translate-y-16 lg:max-w-sm lg:-translate-y-36">
          <div className="flex items-center gap-2">
            <img src="/assets/logo.png" alt="ELYRA" className="h-7 w-7 rounded-full object-cover" />
            <span
              className="anim-label font-editorial text-[11px] uppercase tracking-[0.3em] text-lavender"
              style={{ animationDelay: '0.1s', animationFillMode: 'both' }}
            >
              A world of discovery
            </span>
          </div>

          <h1 className="font-display text-4xl leading-[1.1] text-ivory drop-shadow-[0_2px_18px_rgba(37,38,56,0.55)] sm:text-5xl">
            {HEADLINE_LINE_1.map((word, i) => (
              <span
                key={word}
                className="anim-word mr-[0.3em]"
                style={{ animationDelay: `${0.3 + i * 0.12}s`, animationFillMode: 'both' }}
              >
                {word}
              </span>
            ))}
            <br />
            {HEADLINE_LINE_2_PREFIX.map((word, i) => (
              <span
                key={word}
                className="anim-word mr-[0.3em]"
                style={{ animationDelay: `${0.3 + (HEADLINE_LINE_1.length + i) * 0.12}s`, animationFillMode: 'both' }}
              >
                {word}
              </span>
            ))}
            <span
              className="anim-word italic text-peach"
              style={{
                animationDelay: `${0.3 + (HEADLINE_LINE_1.length + HEADLINE_LINE_2_PREFIX.length) * 0.12}s`,
                animationFillMode: 'both',
              }}
            >
              {HEADLINE_EMPHASIS}
            </span>
          </h1>

          <p
            className="anim-fade-up max-w-sm font-sans text-sm text-ivory/85 drop-shadow-[0_1px_10px_rgba(37,38,56,0.6)] sm:text-base"
            style={{ animationDelay: '1.0s', animationFillMode: 'both' }}
          >
            Bring your curiosity. Discover a better way to understand.
          </p>
        </div>

        {/* ── Floating login panel ── */}
        <div
          className="anim-panel w-full max-w-sm shrink-0 rounded-2xl bg-ivory p-7 shadow-[0_30px_80px_-20px_rgba(37,38,56,0.55)] ring-1 ring-ink/5 sm:p-8 lg:max-w-[23rem]"
          style={{ animationDelay: '0.5s', animationFillMode: 'both' }}
        >
          <div className="mb-6 flex items-center gap-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-ink">
              <img src="/assets/logo.png" alt="" className="h-6 w-6 rounded-full object-cover" />
            </div>
            <span className="font-display text-xl tracking-tight text-ink">ELYRA</span>
          </div>

          <h2 className="mb-1 font-display text-2xl italic text-ink">
            {isRegister ? 'Begin your story.' : 'Welcome back, curious mind.'}
          </h2>
          <p className="mb-6 font-editorial text-[11px] uppercase tracking-[0.2em] text-ink/40">
            {isRegister ? 'Create account' : 'Sign in to continue'}
          </p>

          {error && (
            <div className="mb-4 rounded-lg bg-peach/20 px-3 py-2 text-sm text-ink">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="email" className="mb-1 block text-sm font-medium text-ink/70">
                Email
              </label>
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-ink/15 bg-white px-3 py-2.5 text-sm text-ink outline-none transition focus:border-lavender focus:ring-2 focus:ring-lavender/30"
                placeholder="you@example.com"
              />
            </div>

            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-medium text-ink/70">
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-ink/15 bg-white px-3 py-2.5 pr-10 text-sm text-ink outline-none transition focus:border-lavender focus:ring-2 focus:ring-lavender/30"
                  placeholder="Min. 8 characters"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-ink/40 hover:text-ink/70"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="group relative flex w-full items-center justify-center gap-2 overflow-hidden rounded-lg bg-ink px-4 py-2.5 text-sm font-medium text-ivory transition hover:bg-ink/90 disabled:opacity-60"
            >
              <span className="absolute inset-x-0 bottom-0 h-[3px] bg-lime transition-transform duration-300 group-hover:scale-x-100" style={{ transform: 'scaleX(0.3)' }} />
              {loading && <Loader2 className="h-4 w-4 animate-spin" />}
              {isRegister ? 'Create account' : 'Sign in'}
            </button>
          </form>

          <div className="mt-5 text-center text-sm text-ink/60">
            {isRegister ? 'Already have an account?' : "Don't have an account?"}{' '}
            <button
              onClick={() => { setIsRegister(!isRegister); setError('') }}
              className="font-medium text-lavender hover:text-ink"
            >
              {isRegister ? 'Sign in' : 'Register'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
