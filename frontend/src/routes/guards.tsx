import { Navigate, Outlet, useLocation } from 'react-router'
import { Loader2 } from 'lucide-react'
import { useAuthStore } from '@/store/auth'
import { LogoMark } from '@/components/app/logo'

export function FullPageLoader() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4" role="status" aria-label="Loading">
      <LogoMark className="size-9" />
      <Loader2 className="size-5 animate-spin text-muted-foreground" />
    </div>
  )
}

/** Signed-in users only; remembers where they were going. */
export function RequireAuth() {
  const status = useAuthStore((s) => s.status)
  const location = useLocation()
  if (status === 'loading') return <FullPageLoader />
  if (status === 'anonymous') return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  return <Outlet />
}

/** Finished onboarding only. */
export function RequireOnboarded() {
  const user = useAuthStore((s) => s.user)
  if (user && !user.is_onboarded) return <Navigate to="/onboarding" replace />
  return <Outlet />
}

/** Onboarding page only for users who still need it. */
export function RequireNotOnboarded() {
  const user = useAuthStore((s) => s.user)
  if (user?.is_onboarded) return <Navigate to="/app" replace />
  return <Outlet />
}

/** Sign-in pages bounce signed-in users into the app. */
export function RedirectIfAuthed() {
  const status = useAuthStore((s) => s.status)
  if (status === 'loading') return <FullPageLoader />
  if (status === 'authenticated') return <Navigate to="/app" replace />
  return <Outlet />
}

/** Platform admin area. The backend enforces this too; the guard only avoids a dead page. */
export function RequireSuperAdmin() {
  const user = useAuthStore((s) => s.user)
  if (!user?.is_super_admin) return <Navigate to="/app" replace />
  return <Outlet />
}
