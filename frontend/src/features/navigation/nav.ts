import {
  BarChart3,
  Bot,
  Bug,
  CalendarRange,
  ClipboardList,
  CreditCard,
  FileText,
  FolderKanban,
  Gauge,
  Hand,
  LayoutDashboard,
  ListChecks,
  MessagesSquare,
  PenLine,
  Plug,
  Receipt,
  Settings,
  Shield,
  Users,
  UsersRound,
  Workflow,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  label: string
  to: string
  icon: LucideIcon
  /** All of these permissions are needed to see the item. */
  permissions?: string[]
  /** Set for modules that arrive in a later phase: shown disabled with a "Soon" badge. */
  phase?: number
  end?: boolean
}

export interface NavSection {
  label?: string
  items: NavItem[]
}

export const NAV: NavSection[] = [
  {
    items: [{ label: 'Dashboard', to: '/app', icon: LayoutDashboard, end: true }],
  },
  {
    label: 'Work',
    items: [
      { label: 'Projects', to: '/app/projects', icon: FolderKanban, permissions: ['projects.view'] },
      { label: 'Tasks', to: '/app/tasks', icon: ListChecks, permissions: ['tasks.view'] },
      { label: 'Bugs', to: '/app/bugs', icon: Bug, permissions: ['bugs.report'] },
      { label: 'Messages', to: '/app/messages', icon: MessagesSquare, permissions: ['messages.use'] },
    ],
  },
  {
    label: 'AI',
    items: [
      // The assistant and drafts are for the team; clients only get the analyzer.
      { label: 'Assistant', to: '/app/ai', icon: Bot, permissions: ['ai.use'], end: true },
      { label: 'Requirements', to: '/app/ai/requirements', icon: ClipboardList, permissions: ['ai.requirements'] },
      { label: 'Planner', to: '/app/ai/planner', icon: CalendarRange, permissions: ['ai.use', 'projects.create'] },
      { label: 'Drafts', to: '/app/ai/communication', icon: PenLine, permissions: ['ai.use'] },
      { label: 'AI usage', to: '/app/ai/usage', icon: Gauge, permissions: ['ai.usage.view'] },
    ],
  },
  {
    label: 'Clients',
    items: [
      { label: 'Clients', to: '/app/clients', icon: UsersRound, permissions: ['clients.view'] },
      { label: 'Proposals', to: '/app/proposals', icon: FileText, permissions: ['proposals.view'] },
      { label: 'Invoices', to: '/app/invoices', icon: Receipt, permissions: ['invoices.view'] },
    ],
  },
  {
    label: 'Operations',
    items: [
      { label: 'Workflows', to: '/app/workflows', icon: Workflow, permissions: ['workflows.view'] },
      { label: 'Approvals', to: '/app/workflows/approvals', icon: Hand, permissions: ['workflows.approve'] },
      { label: 'Analytics', to: '/app/analytics', icon: BarChart3, permissions: ['analytics.view'] },
      { label: 'Integrations', to: '/app/integrations', icon: Plug, permissions: ['integrations.manage'] },
      { label: 'Billing', to: '/app/billing', icon: CreditCard, permissions: ['billing.manage'] },
    ],
  },
  {
    label: 'Workspace',
    items: [
      { label: 'Team', to: '/app/team', icon: Users, permissions: ['members.view'] },
      { label: 'Settings', to: '/app/settings', icon: Settings },
    ],
  },
]

export const ADMIN_NAV: NavItem = { label: 'Platform admin', to: '/app/admin', icon: Shield }

/** The nav a member with these permissions sees. Sections with no visible items are dropped. */
export function visibleNav(permissions: string[]): NavSection[] {
  const has = (item: NavItem) => (item.permissions ?? []).every((p) => permissions.includes(p))
  return NAV.map((s) => ({ ...s, items: s.items.filter(has) })).filter((s) => s.items.length > 0)
}
