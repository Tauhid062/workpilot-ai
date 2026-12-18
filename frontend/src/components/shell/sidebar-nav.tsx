import { NavLink } from 'react-router'
import { Badge } from '@/components/ui/badge'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { ADMIN_NAV, visibleNav, type NavItem } from '@/features/navigation/nav'
import { useActiveWorkspace } from '@/features/workspace/api'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

function Item({ item, collapsed, onNavigate }: { item: NavItem; collapsed: boolean; onNavigate?: () => void }) {
  const Icon = item.icon
  const base = cn(
    'group flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] font-medium transition-colors',
    collapsed && 'justify-center px-0',
  )

  if (item.phase) {
    const soon = (
      <span
        aria-disabled="true"
        className={cn(base, 'cursor-not-allowed text-muted-foreground/70')}
        tabIndex={0}
      >
        <Icon className="size-4 shrink-0" />
        {!collapsed && (
          <>
            <span className="flex-1 truncate">{item.label}</span>
            <Badge variant="neutral" className="h-4 px-1.5 text-[10px]">Soon</Badge>
          </>
        )}
      </span>
    )
    return (
      <Tooltip>
        <TooltipTrigger asChild>{soon}</TooltipTrigger>
        <TooltipContent side="right">{item.label} arrives in phase {item.phase}</TooltipContent>
      </Tooltip>
    )
  }

  const link = (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          base,
          isActive
            ? 'bg-sidebar-active text-sidebar-active-foreground'
            : 'text-sidebar-foreground/80 hover:bg-accent hover:text-sidebar-foreground',
        )
      }
    >
      <Icon className="size-4 shrink-0" />
      {!collapsed && <span className="truncate">{item.label}</span>}
    </NavLink>
  )
  if (!collapsed) return link
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{item.label}</TooltipContent>
    </Tooltip>
  )
}

export function SidebarNav({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { workspace } = useActiveWorkspace()
  const isAdmin = useAuthStore((s) => !!s.user?.is_super_admin)
  const sections = visibleNav(workspace?.permissions ?? [])

  return (
    <nav aria-label="Main" className="flex flex-col gap-4">
      {sections.map((section, i) => (
        <div key={section.label ?? i} className="flex flex-col gap-0.5">
          {section.label && !collapsed && (
            <p className="px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{section.label}</p>
          )}
          {section.items.map((item) => (
            <Item key={item.to} item={item} collapsed={collapsed} onNavigate={onNavigate} />
          ))}
        </div>
      ))}
      {isAdmin && (
        <div className="flex flex-col gap-0.5">
          {!collapsed && <p className="px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">Platform</p>}
          <Item item={ADMIN_NAV} collapsed={collapsed} onNavigate={onNavigate} />
        </div>
      )}
    </nav>
  )
}
