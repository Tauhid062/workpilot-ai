import { NavLink, Outlet } from 'react-router'
import { PageHeader } from '@/components/app/page-header'
import { cn } from '@/lib/utils'

const TABS = [
  { to: '/app/admin', label: 'Overview', end: true },
  { to: '/app/admin/users', label: 'Users' },
  { to: '/app/admin/organizations', label: 'Organizations' },
  { to: '/app/admin/audit', label: 'Audit log' },
]

export function AdminLayout() {
  return (
    <div>
      <PageHeader title="Platform admin" description="Every account and workspace on this WorkPilot AI install." />
      <nav aria-label="Admin" className="mb-6 flex gap-1 overflow-x-auto border-b">
        {TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            end={t.end}
            className={({ isActive }) =>
              cn(
                '-mb-px border-b-2 px-3 pb-2.5 text-[13px] font-medium whitespace-nowrap transition-colors',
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
