import { ArrowRight, BookOpen, Eye, EyeOff, MessageCircle, Mic, Search, Sparkles } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ComponentProps, type FormEvent, type ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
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
  const [checked, setChecked] = useState(false)
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const errors = validate(email.trim(), password, isNew)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setChecked(true)
    if (errors.email || errors.password) return
    setFailure('')
    setBusy(true)
    try {
      await (isNew ? register : login)(email.trim(), password)
    } catch (err) {
      setFailure(err instanceof Error ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  function switchMode() {
    setIsNew((v) => !v)
    setChecked(false)
    setFailure('')
  }

  return (
    <form noValidate onSubmit={submit} className="space-y-4">
      <div>
        <h2 className="font-display text-3xl">{isNew ? 'Create your account' : 'Welcome back'}</h2>
        <p className="mt-1 text-sm text-muted">
          {isNew ? 'All you need next is a PDF textbook.' : 'Sign in to open your textbooks.'}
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

/* ── Scroll-based onboarding sections ────────────────────── */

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
  {
    heading: 'Evidence you can',
    accent: 'trace.',
    body: 'Every answer links back to your textbook pages. See the sources, verify the claims, build real understanding.',
    video: '/media/onboarding-5.mp4',
    icon: <Search aria-hidden className="size-6" />,
  },
]

function SectionVideo({ src }: { src: string }) {
  const ref = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const video = ref.current
    if (!video) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          video.currentTime = 0
          video.play().catch(() => {})
        } else {
          video.pause()
        }
      },
      { threshold: 0.3 },
    )
    observer.observe(video)
    return () => observer.disconnect()
  }, [])

  return (
    <video
      ref={ref}
      muted
      loop
      playsInline
      preload="metadata"
      src={src}
      className="size-full rounded-3xl object-cover"
    />
  )
}

function OnboardingSection({ section, index }: { section: Section; index: number }) {
  const isEven = index % 2 === 0
  return (
    <section className="mx-auto grid w-full max-w-6xl items-center gap-8 px-6 py-16 sm:px-10 lg:grid-cols-2 lg:gap-14">
      <div className={`max-w-lg ${isEven ? '' : 'lg:order-2'}`}>
        <span className="mb-4 inline-flex size-12 items-center justify-center rounded-2xl bg-violet/10 text-violet">
          {section.icon}
        </span>
        <h2 className="font-display text-3xl leading-[1.1] sm:text-4xl xl:text-5xl">
          {section.heading} <em className="text-violet">{section.accent}</em>
        </h2>
        <p className="mt-4 max-w-md text-lg leading-relaxed text-muted">{section.body}</p>
      </div>
      <div className={`relative mx-auto aspect-[4/3] w-full max-w-md overflow-hidden rounded-3xl shadow-lift lg:max-w-none ${isEven ? '' : 'lg:order-1'}`}>
        <SectionVideo src={section.video} />
      </div>
    </section>
  )
}

export function LoginPage() {
  const { user } = useAuth()
  if (user) return <Navigate to="/" replace />

  return (
    <main className="min-h-dvh bg-gradient-to-br from-[#f3eef9] via-ivory to-[#fdf0ec]">
      {/* ── Hero: branding + login video background + auth form ── */}
      <section className="relative flex min-h-dvh flex-col lg:flex-row">
        {/* Left: branding with login.mp4 as background */}
        <div className="relative flex flex-1 flex-col justify-center overflow-hidden px-6 py-10 sm:px-12 lg:px-16">
          <video
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            poster="/media/login.webp"
            src="/media/login.mp4"
            className="pointer-events-none absolute inset-0 size-full object-cover opacity-[0.08]"
          />
          <div className="relative z-10">
            <Brand className="mb-8" />
            <h1 className="max-w-lg font-display text-5xl leading-[1.06] text-ink sm:text-6xl xl:text-7xl">
              Every page holds a <em className="text-violet">new universe.</em>
            </h1>
            <p className="mt-5 max-w-md text-lg leading-relaxed text-muted">
              Upload a textbook, ask questions by typing or speaking, and get clear answers with the pages they came from.
            </p>
            <p aria-hidden className="mt-6 flex gap-6 font-mono text-sm tracking-[0.2em] text-violet/70">
              <span>READ</span>
              <span>EXPLORE</span>
              <span>DISCOVER</span>
            </p>
          </div>
        </div>

        {/* Right: auth form */}
        <div className="flex shrink-0 items-center justify-center p-6 sm:p-10 lg:w-[min(42%,480px)]">
          <div className="w-full max-w-sm animate-enter rounded-3xl bg-ivory p-6 shadow-lift sm:p-8">
            <AuthForm />
          </div>
        </div>
      </section>

      {/* ── Scroll-based onboarding sections ── */}
      <div className="divide-y divide-line/40">
        {SECTIONS.map((section, i) => (
          <OnboardingSection key={i} section={section} index={i} />
        ))}
      </div>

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
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          >
            Get started <ArrowRight aria-hidden className="size-5" />
          </Button>
        </div>
      </section>
    </main>
  )
}
