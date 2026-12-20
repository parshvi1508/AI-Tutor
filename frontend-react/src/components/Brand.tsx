export function Brand({ compact = false, className = '' }: { compact?: boolean; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <img
        src="/media/logo.webp"
        alt={compact ? 'ELYRA' : ''}
        width={36}
        height={32}
        className="h-8 w-auto rounded-lg"
        style={{ mixBlendMode: 'multiply' }}
      />
      {!compact && <span className="text-lg font-bold tracking-[0.08em]">ELYRA</span>}
    </span>
  )
}
