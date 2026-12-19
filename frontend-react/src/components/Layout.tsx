import { LogOut, Settings, Upload } from 'lucide-react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { Sidebar } from './Sidebar'

export function Layout() {
  const { user, logout } = useAuth()
  const location = useLocation()

  return (
    <div className="relative flex h-screen overflow-hidden font-jakarta">
      {/* Ambient brand video: same asset as the auth page, dimmed down to a
          quiet backdrop so it never competes with the working UI on top. */}
      <video
        autoPlay
        muted
        loop
        playsInline
        poster="/assets/login%20assets%201%20book.png"
        className="fixed inset-0 -z-20 h-full w-full object-cover opacity-40 blur-sm"
      >
        <source src="/assets/auth%20bg%20video%20hero%20section%20video.mp4" type="video/mp4" />
      </video>
      <div className="fixed inset-0 -z-10 bg-ink/80" />

      <Sidebar />

      <div className="relative z-10 flex flex-1 flex-col overflow-hidden">
        {/* Header */}
        <header className="flex h-14 items-center justify-between border-b border-ivory/10 bg-ink/70 px-6 backdrop-blur-md">
          <div className="flex items-center gap-2">
            <img src="/assets/logo.png" alt="" className="h-7 w-7 rounded-full bg-ivory object-cover" />
            <span className="font-display text-lg tracking-tight text-ivory">ELYRA</span>
          </div>

          <div className="flex items-center gap-4">
            <Link
              to="/upload"
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                location.pathname === '/upload'
                  ? 'bg-lavender/20 text-lavender'
                  : 'text-ivory/60 hover:bg-ivory/10 hover:text-ivory'
              }`}
            >
              <Upload className="h-4 w-4" />
              Upload
            </Link>
            <Link
              to="/settings"
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                location.pathname === '/settings'
                  ? 'bg-lavender/20 text-lavender'
                  : 'text-ivory/60 hover:bg-ivory/10 hover:text-ivory'
              }`}
            >
              <Settings className="h-4 w-4" />
            </Link>

            <div className="h-5 w-px bg-ivory/15" />

            <span className="font-editorial text-xs text-ivory/50">{user?.email}</span>
            <button
              onClick={logout}
              className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-sm text-ivory/50 transition hover:bg-peach/15 hover:text-peach"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Main content: solid ivory surface so the ambient video never
            competes with reading/working — it only shows through the
            margins and header. */}
        <main className="flex-1 overflow-auto bg-ivory">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
