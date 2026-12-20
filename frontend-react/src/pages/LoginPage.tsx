import { Eye, EyeOff } from 'lucide-react'
import { useId, useState, type ComponentProps, type FormEvent, type ReactNode } from 'react'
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

export function LoginPage() {
  const { user } = useAuth()
  if (user) return <Navigate to="/" replace />

  return (
    <main className="flex min-h-dvh flex-col bg-gradient-to-br from-[#f3eef9] via-ivory to-[#fdf0ec] lg:flex-row">
      {/* Left: branding + video */}
      <div className="flex flex-1 flex-col justify-center px-6 py-10 sm:px-12 lg:px-16">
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

        {/* Video strip */}
        <div className="mt-8 max-w-lg overflow-hidden rounded-2xl shadow-card">
          <video
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            poster="/media/login.webp"
            src="/media/login.mp4"
            className="aspect-video w-full object-cover"
          />
        </div>
      </div>

      {/* Right: auth form */}
      <div className="flex shrink-0 items-center justify-center p-6 sm:p-10 lg:w-[min(42%,480px)]">
        <div className="w-full max-w-sm animate-enter rounded-3xl bg-ivory p-6 shadow-lift sm:p-8">
          <AuthForm />
        </div>
      </div>
    </main>
  )
}
