import { Loader2 } from 'lucide-react'
import type { ComponentProps, ReactNode } from 'react'
import { Link, type LinkProps } from 'react-router-dom'

type Variant = 'primary' | 'accent' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md' | 'lg'

interface Look {
  variant?: Variant
  size?: Size
}

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-ink text-ivory hover:bg-ink/85',
  accent: 'bg-lime text-ink hover:brightness-95',
  secondary: 'border border-line bg-paper text-ink hover:border-ink/30',
  ghost: 'text-ink hover:bg-ink/6',
  danger: 'bg-peach text-ink hover:brightness-95',
}

const SIZES: Record<Size, string> = {
  sm: 'min-h-9 gap-1.5 px-3 text-sm',
  md: 'min-h-11 gap-2 px-4 text-sm',
  lg: 'min-h-12 gap-2 px-6 text-base',
}

const look = ({ variant = 'primary', size = 'md' }: Look, extra = '') =>
  `inline-flex items-center justify-center rounded-xl font-semibold transition duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 ${VARIANTS[variant]} ${SIZES[size]} ${extra}`

export function Button({
  variant,
  size,
  loading = false,
  disabled,
  className,
  children,
  ...props
}: ComponentProps<'button'> & Look & { loading?: boolean }) {
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={look({ variant, size }, className)}
    >
      {loading && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {children}
    </button>
  )
}

export function ButtonLink({ variant, size, className, ...props }: LinkProps & Look & { className?: string }) {
  return <Link {...props} className={look({ variant, size }, className)} />
}

/** Icon-only button. `label` is required: it is the accessible name. */
export function IconButton({
  label,
  className = '',
  children,
  ...props
}: ComponentProps<'button'> & { label: string; children: ReactNode }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      {...props}
      className={`inline-flex size-10 shrink-0 items-center justify-center rounded-xl text-muted transition duration-150 hover:bg-ink/6 hover:text-ink disabled:pointer-events-none disabled:opacity-50 ${className}`}
    >
      {children}
    </button>
  )
}
