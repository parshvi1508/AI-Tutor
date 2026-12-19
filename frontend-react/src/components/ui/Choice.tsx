import { useId, type ReactNode } from 'react'

/** Labelled on/off switch. */
export function Switch({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string
  hint?: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  const id = useId()
  return (
    <div className="flex items-center justify-between gap-4">
      <label htmlFor={id} className="min-w-0">
        <span className="block text-sm font-semibold">{label}</span>
        {hint && <span className="block text-sm text-muted">{hint}</span>}
      </label>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative h-7 w-12 shrink-0 rounded-full transition duration-200 ${checked ? 'bg-violet' : 'bg-ink/30'}`}
      >
        <span
          aria-hidden
          className={`absolute left-1 top-1 size-5 rounded-full bg-paper transition duration-200 ${checked ? 'translate-x-5' : ''}`}
        />
      </button>
    </div>
  )
}

export interface Option<T extends string> {
  value: T
  label: string
  hint?: string
}

/** Single choice from a few options, as native radios (arrow keys work). */
export function RadioCards<T extends string>({
  legend,
  options,
  value,
  onChange,
}: {
  legend: ReactNode
  options: readonly Option<T>[]
  value: T
  onChange: (value: T) => void
}) {
  const name = useId()
  return (
    <fieldset>
      <legend className="mb-3 text-sm font-semibold">{legend}</legend>
      <div className="grid gap-2 sm:grid-cols-3">
        {options.map((o) => (
          <label
            key={o.value}
            className="rounded-xl border border-line bg-paper p-3 transition duration-150 hover:border-ink/30 has-checked:border-violet has-checked:bg-lavender/20 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-violet"
          >
            <input
              type="radio"
              name={name}
              value={o.value}
              checked={o.value === value}
              onChange={() => onChange(o.value)}
              className="sr-only"
            />
            <span className="block text-sm font-semibold">{o.label}</span>
            {o.hint && <span className="mt-0.5 block text-xs leading-relaxed text-muted">{o.hint}</span>}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
