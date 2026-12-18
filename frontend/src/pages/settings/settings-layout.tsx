import { NavLink, Outlet } from 'react-router'
import { PageHeader } from '@/components/app/page-header'
import { useActiveWorkspace } from '@/features/workspace/api'
import { cn } from '@/lib/utils'

export function SettingsLayout() {
  const { workspace } = useActiveWorkspace()
  const tabs = [
    { to: '/app/settings/profile', label: 'Profile' },
    ...(workspace ? [{ to: '/app/settings/workspace', label: 'Workspace' }, { to: '/app/settings/notifications', label: 'Notifications' }] : []),
    ...(workspace?.permissions.includes('audit.view') ? [{ to: '/app/settings/audit', label: 'Audit log' }] : []),
  ]
  return (
    <div>
      <PageHeader title="Settings" />
      <nav aria-label="Settings" className="mb-6 flex gap-1 border-b">
        {tabs.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) =>
              cn(
                '-mb-px border-b-2 px-3 pb-2.5 text-[13px] font-medium transition-colors',
                isActive ? 'border-primary text-foreground' : 'border-transparent text-muted-foreground hover:text-foreground',
              )
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  )
}
