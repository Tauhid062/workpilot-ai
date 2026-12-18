import { motion } from 'framer-motion'
import {
  ArrowRight,
  Bot,
  Briefcase,
  Building2,
  CalendarRange,
  Check,
  FolderKanban,
  GanttChart,
  KanbanSquare,
  LockKeyhole,
  Receipt,
  ShieldCheck,
  UserRound,
  Users,
  UsersRound,
  Workflow,
  type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router'
import { Logo } from '@/components/app/logo'
import { ThemeToggle } from '@/components/app/theme-toggle'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useAuthStore } from '@/store/auth'

interface Feature {
  icon: LucideIcon
  title: string
  text: string
  /** Not built yet: shown honestly as coming soon. */
  soon?: boolean
}

const FEATURES: Feature[] = [
  { icon: FolderKanban, title: 'Projects in four views', text: 'Board, list, timeline and calendar, with milestones and progress that come from the real tasks.' },
  { icon: KanbanSquare, title: 'A board you can drag', text: 'Move tasks between columns with a mouse or the keyboard. Every change is kept in the task history.' },
  { icon: UsersRound, title: 'Client portal', text: 'Clients see their own projects, milestones and updates, and send change requests. Internal notes stay internal.' },
  { icon: Users, title: 'Team workload', text: 'Skills and weekly capacity for each person, so you can see who has room before you assign work.' },
  { icon: Bot, title: 'AI project planner', text: 'Turn a brief into milestones and tasks that you review before anything is created.' },
  { icon: Workflow, title: 'Workflow automation', text: 'Approvals, reminders and hand-offs on a visual builder.' },
  { icon: Receipt, title: 'Proposals and invoices', text: 'Send proposals, track invoices and keep billing next to the work.' },
  { icon: CalendarRange, title: 'Analytics', text: 'Delivery, utilisation and client health across every project.' },
]

const ROLES: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: Building2, title: 'Agency owners', text: 'Every project, client and teammate in one place, with roles that control who sees what.' },
  { icon: Briefcase, title: 'Project managers', text: 'Plan milestones, assign work and spot overdue tasks before the client does.' },
  { icon: UserRound, title: 'Developers and designers', text: 'A clear list of your tasks, with subtasks, comments and the history of each change.' },
  { icon: UsersRound, title: 'Clients', text: 'A calm portal with progress, upcoming milestones and a simple way to ask for changes.' },
]

const TRUST = [
  'Permissions are checked on the server for every request, not only hidden in the interface.',
  'Each workspace is kept apart; clients only see projects linked to their own account.',
  'Every important change is written to an audit log your admins can read.',
  'Card details are never stored by WorkPilot AI.',
]

export function LandingPage() {
  const authed = useAuthStore((s) => s.status === 'authenticated')
  return (
    <div className="min-h-dvh bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b bg-background/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/" aria-label="WorkPilot AI home"><Logo /></Link>
          <nav className="hidden items-center gap-6 text-sm text-muted-foreground md:flex" aria-label="Page sections">
            <a href="#features" className="hover:text-foreground">Features</a>
            <a href="#roles" className="hover:text-foreground">Who it's for</a>
            <a href="#security" className="hover:text-foreground">Security</a>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            {authed ? (
              <Button asChild size="sm"><Link to="/app">Open the app <ArrowRight /></Link></Button>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm"><Link to="/login">Sign in</Link></Button>
                <Button asChild size="sm"><Link to="/register">Get started</Link></Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div className="pointer-events-none absolute inset-x-0 -top-40 h-[32rem] bg-[radial-gradient(ellipse_at_top,var(--primary-soft),transparent_65%)]" aria-hidden />
          <div className="relative mx-auto grid max-w-6xl gap-12 px-4 pt-16 pb-20 sm:px-6 lg:grid-cols-2 lg:items-center lg:pt-24">
            <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
              <Badge variant="info" className="mb-4">For agencies, teams and freelancers</Badge>
              <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
                Run client projects without the spreadsheet chase.
              </h1>
              <p className="mt-5 max-w-xl text-lg text-pretty text-muted-foreground">
                WorkPilot AI keeps projects, tasks, your team's workload and your clients in one workspace, with a portal your clients can actually use.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button asChild size="lg"><Link to={authed ? '/app' : '/register'}>{authed ? 'Open the app' : 'Create a free workspace'} <ArrowRight /></Link></Button>
                {!authed && <Button asChild size="lg" variant="outline"><Link to="/login">Sign in</Link></Button>}
              </div>
              <p className="mt-4 text-sm text-muted-foreground">No card needed to start.</p>
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, delay: 0.1 }}>
              <BoardPreview />
            </motion.div>
          </div>
        </section>

        <section id="features" className="border-t bg-muted/30 py-20">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Everything a delivery team needs</h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">Every module below is ready to use today.</p>
            <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {FEATURES.map((f) => (
                <div key={f.title} className="rounded-xl border bg-card p-5">
                  <div className="mb-4 flex items-center justify-between">
                    <span className="flex size-9 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-foreground"><f.icon className="size-4" /></span>
                    {f.soon && <Badge variant="neutral">Coming soon</Badge>}
                  </div>
                  <h3 className="font-semibold">{f.title}</h3>
                  <p className="mt-1.5 text-sm text-muted-foreground">{f.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="roles" className="py-20">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">One workspace, a view for each role</h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">Everyone signs in to the same workspace and sees the dashboard and tools that fit their job.</p>
            <div className="mt-10 grid gap-6 sm:grid-cols-2">
              {ROLES.map((r) => (
                <div key={r.title} className="flex gap-4">
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl border bg-card"><r.icon className="size-5 text-primary" /></span>
                  <div>
                    <h3 className="font-semibold">{r.title}</h3>
                    <p className="mt-1 text-sm text-muted-foreground">{r.text}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="security" className="border-t bg-muted/30 py-20">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 sm:px-6 lg:grid-cols-2">
            <div>
              <span className="flex size-10 items-center justify-center rounded-xl bg-primary-soft text-primary-soft-foreground"><ShieldCheck className="size-5" /></span>
              <h2 className="mt-4 text-2xl font-semibold tracking-tight sm:text-3xl">Built so clients only see what's theirs</h2>
              <p className="mt-2 text-muted-foreground">Client work is sensitive. These rules are part of how the product is built.</p>
            </div>
            <ul className="space-y-3">
              {TRUST.map((t) => (
                <li key={t} className="flex gap-3 rounded-lg border bg-card p-4 text-sm">
                  <LockKeyhole className="mt-0.5 size-4 shrink-0 text-primary" />
                  {t}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="py-20">
          <div className="mx-auto max-w-3xl px-4 text-center sm:px-6">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Bring your next project in</h2>
            <p className="mt-2 text-muted-foreground">Create a workspace, invite your team and your first client, and plan the work on a board.</p>
            <Button asChild size="lg" className="mt-8"><Link to={authed ? '/app' : '/register'}>{authed ? 'Open the app' : 'Get started'} <ArrowRight /></Link></Button>
          </div>
        </section>
      </main>

      <footer className="border-t py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 text-sm text-muted-foreground sm:flex-row sm:px-6">
          <Logo />
          <span>© {new Date().getFullYear()} WorkPilot AI</span>
        </div>
      </footer>
    </div>
  )
}

/** A static picture of the board, drawn in HTML so it follows the theme. */
function BoardPreview() {
  const cols = [
    { title: 'To do', dot: 'bg-slate-400', cards: [{ t: 'Write the onboarding emails', c: '#0ea5e9' }, { t: 'Collect product photos', c: '#10b981' }] },
    { title: 'In progress', dot: 'bg-sky-500', cards: [{ t: 'Checkout page design', c: '#6366f1' }, { t: 'Payment provider setup', c: '#6366f1' }] },
    { title: 'Done', dot: 'bg-emerald-500', cards: [{ t: 'Brand colours approved', c: '#f59e0b' }] },
  ]
  return (
    <div className="rounded-2xl border bg-card p-4 shadow-xl shadow-primary/5" aria-label="Example project board" role="img">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-semibold"><span className="size-2.5 rounded-sm bg-indigo-500" /> Storefront redesign</div>
        <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground"><GanttChart className="size-3.5" /> 62% done</span>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {cols.map((col) => (
          <div key={col.title} className="rounded-xl bg-muted/60 p-2">
            <p className="mb-2 flex items-center gap-1.5 px-1 text-xs font-medium text-muted-foreground"><span className={`size-2 rounded-full ${col.dot}`} />{col.title}</p>
            <div className="space-y-2">
              {col.cards.map((card) => (
                <div key={card.t} className="rounded-lg border bg-card p-2.5 text-xs shadow-sm">
                  <span className="mb-1.5 block h-1 w-8 rounded-full" style={{ background: card.c }} />
                  <span className="flex items-start gap-1">{col.title === 'Done' && <Check className="size-3 shrink-0 text-success" />}{card.t}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
