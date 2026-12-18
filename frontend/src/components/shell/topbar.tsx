import { LogOut, Menu, Search, Settings, Shield, UserRound } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router'
import { ThemeToggle } from '@/components/app/theme-toggle'
import { UserAvatar } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useLogout } from '@/features/auth/api'
import { NotificationBell } from './notification-bell'
import { NAV, ADMIN_NAV } from '@/features/navigation/nav'
import { useAuthStore } from '@/store/auth'

const EXTRA_TITLES: Record<string, string> = {
  '/app/settings/profile': 'Profile',
  '/app/settings/workspace': 'Workspace',
  '/app/settings/audit': 'Audit log',
  '/app/workspaces/new': 'New workspace',
  '/app/admin/users': 'Users',
  '/app/admin/organizations': 'Organizations',
  '/app/admin/audit': 'Audit log',
}

function useBreadcrumbs() {
  const { pathname } = useLocation()
  const items = [...NAV.flatMap((s) => s.items), ADMIN_NAV]
  const crumbs: { label: string; to: string }[] = []
  const top = items
    .filter((i) => i.to !== '/app' && (pathname === i.to || pathname.startsWith(i.to + '/')))
    .sort((a, b) => b.to.length - a.to.length)[0]
  if (top) crumbs.push({ label: top.label, to: top.to })
  else crumbs.push({ label: 'Dashboard', to: '/app' })
  if (EXTRA_TITLES[pathname]) crumbs.push({ label: EXTRA_TITLES[pathname], to: pathname })
  return crumbs
}

export function Topbar({ onOpenSearch, onOpenMobileNav }: { onOpenSearch: () => void; onOpenMobileNav: () => void }) {
  const user = useAuthStore((s) => s.user)!
  const logout = useLogout()
  const navigate = useNavigate()
  const crumbs = useBreadcrumbs()

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/85 px-4 backdrop-blur sm:px-6">
      <Button variant="ghost" size="icon-sm" className="lg:hidden" aria-label="Open navigation" onClick={onOpenMobileNav}>
        <Menu />
      </Button>
      <nav aria-label="Breadcrumb" className="min-w-0 flex-1">
        <ol className="flex items-center gap-1.5 text-[13px]">
          {crumbs.map((c, i) => (
            <li key={c.to} className="flex min-w-0 items-center gap-1.5">
              {i > 0 && <span className="text-muted-foreground/60">/</span>}
              {i === crumbs.length - 1 ? (
                <span className="truncate font-medium" aria-current="page">{c.label}</span>
              ) : (
                <Link to={c.to} className="truncate text-muted-foreground hover:text-foreground">{c.label}</Link>
              )}
            </li>
          ))}
        </ol>
      </nav>

      <button
        type="button"
        onClick={onOpenSearch}
        className="hidden h-8 w-64 cursor-pointer items-center gap-2 rounded-md border bg-card px-2.5 text-[13px] text-muted-foreground shadow-xs hover:border-primary/30 md:flex"
      >
        <Search className="size-4" />
        <span className="flex-1 text-left">Search…</span>
        <kbd className="rounded border bg-muted px-1.5 font-sans text-[11px]">⌘K</kbd>
      </button>
      <Button variant="ghost" size="icon-sm" className="md:hidden" aria-label="Search" onClick={onOpenSearch}>
        <Search />
      </Button>

      <NotificationBell />
      <ThemeToggle />

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button type="button" aria-label="Account menu" className="cursor-pointer rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring/40">
            <UserAvatar name={user.full_name || user.email} src={user.avatar_url || undefined} />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          <div className="px-2 py-2">
            <p className="truncate text-[13px] font-medium">{user.full_name}</p>
            <p className="truncate text-xs text-muted-foreground">{user.email}</p>
          </div>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => navigate('/app/settings/profile')}>
            <UserRound /> Profile
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => navigate('/app/settings/workspace')}>
            <Settings /> Workspace settings
          </DropdownMenuItem>
          {user.is_super_admin && (
            <DropdownMenuItem onSelect={() => navigate('/app/admin')}>
              <Shield /> Platform admin
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => logout.mutate()}>
            <LogOut /> Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  )
}
