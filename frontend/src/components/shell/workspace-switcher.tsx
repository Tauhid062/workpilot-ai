import { Check, ChevronsUpDown, Plus } from 'lucide-react'
import { useNavigate } from 'react-router'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useActiveWorkspace } from '@/features/workspace/api'
import { useSwitchWorkspace } from '@/features/workspace/use-workspace-sync'
import { ROLE_LABELS } from '@/components/app/role-badge'
import { cn, initials } from '@/lib/utils'

function OrgMark({ name, className }: { name: string; className?: string }) {
  return (
    <span className={cn('flex size-7 shrink-0 items-center justify-center rounded-md bg-primary text-[11px] font-semibold text-primary-foreground', className)}>
      {initials(name)}
    </span>
  )
}

export function WorkspaceSwitcher({ collapsed = false }: { collapsed?: boolean }) {
  const { workspace, workspaces } = useActiveWorkspace()
  const switchTo = useSwitchWorkspace()
  const navigate = useNavigate()

  if (!workspace) {
    return (
      <button
        type="button"
        onClick={() => navigate('/app')}
        className="flex w-full cursor-pointer items-center gap-2 rounded-lg border border-dashed px-2 py-2 text-[13px] text-muted-foreground hover:bg-accent"
      >
        <Plus className="size-4" /> {!collapsed && 'Set up a workspace'}
      </button>
    )
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label="Switch workspace"
          className={cn(
            'flex w-full cursor-pointer items-center gap-2.5 rounded-lg p-1.5 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/30',
            collapsed && 'justify-center',
          )}
        >
          <OrgMark name={workspace.organization.name} />
          {!collapsed && (
            <>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-semibold">{workspace.organization.name}</span>
                <span className="block truncate text-[11px] text-muted-foreground">{ROLE_LABELS[workspace.role]}</span>
              </span>
              <ChevronsUpDown className="size-4 text-muted-foreground" />
            </>
          )}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel>Workspaces</DropdownMenuLabel>
        {workspaces.map((w) => (
          <DropdownMenuItem key={w.organization.id} onSelect={() => switchTo(w.organization.id)}>
            <OrgMark name={w.organization.name} className="size-6 text-[10px]" />
            <span className="min-w-0 flex-1">
              <span className="block truncate">{w.organization.name}</span>
              <span className="block text-[11px] text-muted-foreground">{ROLE_LABELS[w.role]}</span>
            </span>
            {w.organization.id === workspace.organization.id && <Check className="!text-primary" />}
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate('/app/workspaces/new')}>
          <Plus /> New workspace
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
