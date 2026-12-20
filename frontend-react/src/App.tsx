import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ErrorBoundary } from './components/ErrorBoundary'
import { RequireAuth } from './components/RequireAuth'
import { PageSpinner } from './components/ui/Feedback'
import { LibraryProvider } from './features/library/LibraryProvider'
import { AuthProvider } from './lib/auth'
import { hasSeenOnboarding } from './lib/onboarding'
import { DashboardPage } from './pages/DashboardPage'
import { LearnPage } from './pages/LearnPage'
import { LoginPage } from './pages/LoginPage'

const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })))
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))
const UploadPage = lazy(() => import('./pages/UploadPage').then((m) => ({ default: m.UploadPage })))
const OnboardingPage = lazy(() => import('./pages/OnboardingPage').then((m) => ({ default: m.OnboardingPage })))

function DashboardOrOnboarding() {
  if (!hasSeenOnboarding()) return <Navigate to="/onboarding" replace />
  return <DashboardPage />
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/onboarding"
            element={
              <RequireAuth>
                <Suspense fallback={<PageSpinner />}>
                  <OnboardingPage />
                </Suspense>
              </RequireAuth>
            }
          />
          <Route
            element={
              <RequireAuth>
                <LibraryProvider>
                  <AppShell />
                </LibraryProvider>
              </RequireAuth>
            }
          >
            <Route path="/" element={<DashboardOrOnboarding />} />
            <Route path="/learn" element={<LearnPage />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/chat/:documentId" element={<ChatPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </ErrorBoundary>
  )
}
