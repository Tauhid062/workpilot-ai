import { LogOut, Moon, Plus, Sun, UserPlus } from 'lucide-react'
import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { useLogout } from '@/features/auth/api'
import { ADMIN_NAV, visibleNav } from '@/features/navigation/nav'
import { useActiveWorkspace } from '@/features/workspace/api'
import { useSwitchWorkspace } from '@/features/workspace/use-workspace-sync'
import { useAuthStore } from '@/store/auth'
import { useThemeStore } from '@/store/theme'

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const navigate = useNavigate()
  const { workspace, workspaces } = useActiveWorkspace()
  const switchTo = useSwitchWorkspace()
  const isAdmin = useAuthStore((s) => !!s.user?.is_super_admin)
  const { resolved, setPreference } = useThemeStore()
  const logout = useLogout()
  const perms = workspace?.permissions ?? []

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        onOpenChange(!open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onOpenChange])

  const run = (fn: () => void) => () => {
    onOpenChange(false)
    fn()
  }

  const pages = visibleNav(perms).flatMap((s) => s.items).filter((i) => !i.phase)
  if (isAdmin) pages.push(ADMIN_NAV)

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput placeholder="Search pages and actions…" />
      <CommandList>
        <CommandEmpty>Nothing matches that.</CommandEmpty>
        <CommandGroup heading="Go to">
          {pages.map((p) => (
            <CommandItem key={p.to} value={`go ${p.label}`} onSelect={run(() => navigate(p.to))}>
              <p.icon /> {p.label}
            </CommandItem>
          ))}
          <CommandItem value="go profile settings" onSelect={run(() => navigate('/app/settings/profile'))}>
            Profile settings
          </CommandItem>
        </CommandGroup>
        <CommandGroup heading="Actions">
          {perms.includes('members.invite') && (
            <CommandItem value="invite teammate member" onSelect={run(() => navigate('/app/team?invite=1'))}>
              <UserPlus /> Invite a teammate
            </CommandItem>
          )}
          <CommandItem value="new workspace create" onSelect={run(() => navigate('/app/workspaces/new'))}>
            <Plus /> New workspace
          </CommandItem>
          <CommandItem value="toggle theme dark light" onSelect={run(() => setPreference(resolved === 'dark' ? 'light' : 'dark'))}>
            {resolved === 'dark' ? <Sun /> : <Moon />} Switch to {resolved === 'dark' ? 'light' : 'dark'} mode
          </CommandItem>
          <CommandItem value="sign out log out" onSelect={run(() => logout.mutate())}>
            <LogOut /> Sign out
          </CommandItem>
        </CommandGroup>
        {workspaces.length > 1 && (
          <CommandGroup heading="Switch workspace">
            {workspaces
              .filter((w) => w.organization.id !== workspace?.organization.id)
              .map((w) => (
                <CommandItem key={w.organization.id} value={`workspace ${w.organization.name}`} onSelect={run(() => switchTo(w.organization.id))}>
                  {w.organization.name}
                </CommandItem>
              ))}
          </CommandGroup>
        )}
      </CommandList>
    </CommandDialog>
  )
}
