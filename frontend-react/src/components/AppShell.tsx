import { GraduationCap, House, LogOut, Plus, Settings, type LucideIcon } from 'lucide-react'
import { Suspense } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth-context'
import { Brand } from './Brand'
import { IconButton } from './ui/Button'
import { PageSpinner } from './ui/Feedback'

const NAV: { to: string; label: string; icon: LucideIcon }[] = [
  { to: '/', label: 'Overview', icon: House },
  { to: '/learn', label: 'AI Tutor', icon: GraduationCap },
  { to: '/upload', label: 'Add textbook', icon: Plus },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function NavItem({ to, label, icon: Icon, rail }: (typeof NAV)[number] & { rail: boolean }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      title={rail ? label : undefined}
      className={({ isActive }) =>
        `flex min-h-11 flex-1 items-center justify-center gap-1 rounded-xl px-1 text-[11px] font-semibold transition duration-150 max-lg:flex-col max-lg:py-1.5 lg:flex-none lg:gap-3 lg:px-3 lg:text-sm ${
          rail ? '' : 'lg:justify-start'
        } ${isActive ? 'bg-mint text-ink' : 'text-muted hover:bg-ink/5 hover:text-ink'}`
      }
    >
      <Icon aria-hidden className="size-5 shrink-0" strokeWidth={1.75} />
      <span className={`whitespace-nowrap ${rail ? 'lg:sr-only' : ''}`}>{label}</span>
    </NavLink>
  )
}

/** Signed-in frame: sidebar on desktop, bottom tabs below `lg`. The sidebar
 * shrinks to icons in the workspace, where the panels need the width. */
export function AppShell() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const rail = pathname.startsWith('/chat/')

  return (
    <div className="flex h-dvh flex-col lg:flex-row">
      <a href="#main" className="sr-only z-50 rounded-lg bg-ink px-4 py-2 text-ivory focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        Skip to content
      </a>

      <nav
        aria-label="Main"
        className={`order-last flex shrink-0 gap-1 border-line bg-ivory p-1.5 pb-[max(0.375rem,env(safe-area-inset-bottom))] max-lg:border-t lg:order-first lg:flex-col lg:border-r lg:p-4 ${
          rail ? 'lg:w-[76px]' : 'lg:w-60'
        }`}
      >
        <Link to="/" className={`mb-6 hidden rounded-lg lg:inline-flex ${rail ? 'justify-center' : 'px-2'}`}>
          <Brand compact={rail} />
        </Link>
        {NAV.map((item) => (
          <NavItem key={item.to} {...item} rail={rail} />
        ))}
        <div className={`mt-auto hidden items-center gap-2 lg:flex ${rail ? 'justify-center' : ''}`}>
          {!rail && (
            <span title={user?.email} className="min-w-0 flex-1 truncate px-2 text-sm text-muted">
              {user?.email}
            </span>
          )}
          <IconButton label="Sign out" onClick={logout}>
            <LogOut aria-hidden className="size-4.5" />
          </IconButton>
        </div>
      </nav>

      <main id="main" tabIndex={-1} className="min-h-0 min-w-0 flex-1 overflow-y-auto outline-none">
        <Suspense fallback={<PageSpinner />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}
