import { ArrowDown, ArrowRight, BookOpen, Eye, EyeOff, MessageCircle, Mic, Sparkles } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ComponentProps, type FormEvent, type ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { VideoBackdrop } from '../components/ui/VideoBackdrop'
import { usePreferences } from '../lib/preferences'
import { Legal } from '../components/Legal'
import { Brand } from '../components/Brand'
import { Button, IconButton } from '../components/ui/Button'
import { Notice } from '../components/ui/Feedback'
import { useAuth } from '../lib/auth-context'

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const MIN_PASSWORD = 8

function Field({
  label,
  error,
  trailing,
  ...props
}: ComponentProps<'input'> & { label: string; error?: string; trailing?: ReactNode }) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">
        {label}
      </label>
      <div
        className={`flex items-center rounded-xl border bg-white focus-within:border-violet focus-within:ring-1 focus-within:ring-violet ${
          error ? 'border-ink' : 'border-ink/25'
        }`}
      >
        <input
          id={id}
          aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : undefined}
          {...props}
          className="min-h-12 min-w-0 flex-1 rounded-xl bg-transparent px-4 text-base outline-none"
        />
        {trailing}
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1.5 text-sm">
          {error}
        </p>
      )}
    </div>
  )
}

function validate(email: string, password: string, isNew: boolean) {
  const shortPassword = isNew && password.length < MIN_PASSWORD ? `Use at least ${MIN_PASSWORD} characters.` : ''
  return {
    email: EMAIL.test(email) ? '' : 'Enter an email address like name@example.com.',
    password: password ? shortPassword : 'Enter a password.',
  }
}

function AuthForm() {
  const { login, register } = useAuth()
  const [isNew, setIsNew] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [accepted, setAccepted] = useState(false)
  const [checked, setChecked] = useState(false)
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const errors = validate(email.trim(), password, isNew)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setChecked(true)
    if (errors.email || errors.password || (isNew && !accepted)) return
    setFailure('')
    setBusy(true)
    try {
      if (isNew) await register(email.trim(), password, accepted)
      else await login(email.trim(), password)
    } catch (err) {
      setFailure(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  function switchMode() {
    setAccepted(false)
    setIsNew((v) => !v)
    setChecked(false)
    setFailure('')
  }

  return (
    <form noValidate onSubmit={submit} className="space-y-4">
      <div>
        <h2 className="font-display text-3xl">{isNew ? 'Create your account' : 'Welcome back'}</h2>
        <p className="mt-1 text-sm text-muted">
          {isNew ? 'All you need next is a textbook PDF or image.' : 'Sign in to open your textbooks.'}
        </p>
      </div>
      {failure && <Notice>{failure}</Notice>}
      <Field
        label="Email"
        type="email"
        autoComplete="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        error={checked ? errors.email : ''}
      />
      <Field
        label="Password"
        type={visible ? 'text' : 'password'}
        autoComplete={isNew ? 'new-password' : 'current-password'}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        error={checked ? errors.password : ''}
        trailing={
          <IconButton label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible((v) => !v)} className="mr-1">
            {visible ? <EyeOff aria-hidden className="size-5" /> : <Eye aria-hidden className="size-5" />}
          </IconButton>
        }
      />
      {isNew && <>
        <Legal />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" required checked={accepted} onChange={e => setAccepted(e.target.checked)} />
          I agree to the Terms of Service
        </label>
        {checked && !accepted && <p role="alert">Accept the terms to create an account.</p>}
      </>}
      <Button type="submit" size="lg" className="w-full" loading={busy}>
        {isNew ? 'Create account' : 'Sign in'}
      </Button>
      <p className="text-center text-sm text-muted">
        {isNew ? 'Already have an account?' : 'New to ELYRA?'}{' '}
        <button type="button" className="min-h-9 font-semibold text-violet underline underline-offset-4" onClick={switchMode}>
          {isNew ? 'Sign in' : 'Create an account'}
        </button>
      </p>
    </form>
  )
}

/* ── Scroll-driven cinematic onboarding ────────────────────── */

interface Section {
  heading: string
  accent: string
  body: string
  video: string
  icon: ReactNode
}

const SECTIONS: Section[] = [
  {
    heading: 'Your books. Your',
    accent: 'learning universe.',
    body: 'Bring your prescribed textbooks and turn them into a space where every concept makes sense.',
    video: '/media/onboarding-1.mp4',
    icon: <BookOpen aria-hidden className="size-6" />,
  },
  {
    heading: 'Questions are',
    accent: 'always welcome.',
    body: 'Type your questions or use your voice. ELYRA is ready to explore concepts with you.',
    video: '/media/onboarding-2.mp4',
    icon: <MessageCircle aria-hidden className="size-6" />,
  },
  {
    heading: 'Make every',
    accent: 'concept click.',
    body: 'Explore clear explanations grounded in your textbook, with references to the original pages.',
    video: '/media/onboarding-3.mp4',
    icon: <Sparkles aria-hidden className="size-6" />,
  },
  {
    heading: 'Ask with your',
    accent: 'voice.',
    body: 'Speak your questions naturally. ELYRA transcribes and answers, so your hands stay free.',
    video: '/media/onboarding-4.mp4',
    icon: <Mic aria-hidden className="size-6" />,
  },
]

function ScrollDrivenOnboarding() {
  const stage = useRef<HTMLElement>(null)
  const { motion } = usePreferences()

  useEffect(() => {
    const root = stage.current
    if (!root) return
    const scenes = Array.from(root.querySelectorAll('article'))
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    const compact = window.matchMedia('(max-height: 540px)')
    const savingData = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData
    let frame = 0
    function paint() {
      frame = 0
      if (!root) return
      const animated = motion && !reduced.matches && !savingData
      const pinned = animated && !compact.matches
      root.classList.toggle('story-pinned', pinned)
      const bounds = root.getBoundingClientRect()
      const height = window.innerHeight
      const position = -bounds.top / Math.max(1, bounds.height - height) * (scenes.length - 0.55)
      scenes.forEach((scene, i) => {
        const video = scene.querySelector('video')!
        const offset = position - i
        const enter = i === 0 ? 1 : Math.min(1, Math.max(0, (offset + 0.58) / 0.58))
        const leave = i === scenes.length - 1 ? 0 : Math.min(1, Math.max(0, (offset - 0.42) / 0.58))
        const visible = pinned ? bounds.top < height && bounds.bottom > 0 && enter > 0 && leave < 1
          : scene.getBoundingClientRect().top < height && scene.getBoundingClientRect().bottom > 0
        if (visible && animated) {
          if (video.paused) void video.play().catch(() => {})
        } else if (!video.paused) video.pause()
        scene.inert = pinned && (enter < 0.5 || leave >= 0.5)
        if (!pinned) return
        const reveal = enter * enter * (3 - 2 * enter)
        const drift = Math.max(-1, Math.min(1, offset))
        scene.style.setProperty('--wash', String(reveal))
        scene.style.setProperty('--cut', (1 - reveal) * 100 + '%')
        scene.style.setProperty('--pan', drift * -8 + '%')
        scene.style.setProperty('--zoom', String(1.04 + Math.abs(drift) * 0.13))
        scene.style.setProperty('--rise', (1 - reveal - leave) * 90 + 'px')
        scene.style.setProperty('--fade', String(Math.max(0, Math.min(1, reveal * 2.6 - 1.35, 1 - leave * 2.2))))
      })
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(paint)
    }
    paint()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    reduced.addEventListener('change', schedule)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      reduced.removeEventListener('change', schedule)
    }
  }, [motion])

  return (
    <section id="discover" ref={stage} aria-label="Explore ELYRA" style={{ '--scenes': SECTIONS.length } as React.CSSProperties}>
      <div className="story-stage">
        {SECTIONS.map((section, i) => (
          <article key={section.video} className="story-scene">
            <div className="story-film">
              <video
                aria-hidden
                muted
                loop
                playsInline
                preload="none"
                poster={section.video.replace('.mp4', '.webp')}
                src={section.video}
              />
            </div>
            <div className="story-copy">
              <div className="mb-5 flex items-center gap-4 text-violet">
                {section.icon}
                <span className="font-mono text-sm tracking-widest">0{i + 1} / 0{SECTIONS.length}</span>
              </div>
              <h2 className="font-display text-4xl leading-[1.06] sm:text-5xl xl:text-6xl">
                {section.heading} <em className="text-violet">{section.accent}</em>
              </h2>
              <p className="mt-4 max-w-md leading-relaxed text-muted sm:text-lg">{section.body}</p>
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}

export function LoginPage() {
  const { user } = useAuth()
  if (user) return <Navigate to="/" replace />

  return (
    <main className="min-h-dvh bg-gradient-to-br from-[#f3eef9] via-ivory to-[#fdf0ec]">
      <section className="login-hero">
        <div className="login-film">
          <VideoBackdrop scene="login" />
        </div>
        <div className="login-intro">
          <Brand className="mb-6 sm:mb-9" />
          <h1 className="font-display leading-[1.02]">
            Every page holds a <em className="text-violet">new universe.</em>
          </h1>
          <p className="mt-5 max-w-sm leading-relaxed text-ink sm:text-lg">
            Upload a textbook, ask questions by typing or speaking, and get clear answers with the pages they came from.
          </p>
        </div>
        <div className="login-form w-full max-w-sm animate-enter rounded-3xl bg-ivory/95 p-6 shadow-lift sm:p-8">
          <AuthForm />
        </div>
        <a href="#discover" className="login-explore inline-flex items-center gap-3 font-mono text-xs font-semibold tracking-[0.16em]">
          <ArrowDown aria-hidden className="size-4" /> EXPLORE ELYRA
        </a>
      </section>

      {/* ── Scroll-driven cinematic onboarding ── */}
      <ScrollDrivenOnboarding />

      {/* ── Final CTA ── */}
      <section className="px-6 py-20 text-center sm:px-10">
        <div className="mx-auto max-w-2xl">
          <h2 className="font-display text-4xl leading-[1.1] sm:text-5xl">
            Ready to <em className="text-violet">discover more?</em>
          </h2>
          <p className="mt-4 text-lg text-muted">Your learning universe awaits. Create an account and upload your first textbook.</p>
          <Button
            size="lg"
            variant="accent"
            className="mt-8 text-lg!"
            onClick={() => window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })}
          >
            Get started <ArrowRight aria-hidden className="size-5" />
          </Button>
        </div>
      </section>
    </main>
  )
}
