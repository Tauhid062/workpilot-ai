import type { ReactNode } from 'react'
import { CheckCircle2, Sparkles, Workflow } from 'lucide-react'
import { Link } from 'react-router'
import { Logo } from '@/components/app/logo'
import { ThemeToggle } from '@/components/app/theme-toggle'

const points = [
  { icon: Sparkles, title: 'Plan with AI', text: 'Turn a client brief into scoped tasks and milestones you approve.' },
  { icon: Workflow, title: 'Automate the busywork', text: 'Build workflows that run in the background, with approvals where they matter.' },
  { icon: CheckCircle2, title: 'Keep clients in the loop', text: 'A clean portal for progress, approvals and invoices.' },
]

export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_minmax(0,520px)] xl:grid-cols-[1fr_600px]">
      <div className="flex flex-col px-6 py-6 sm:px-10">
        <header className="flex items-center justify-between">
          <Link to="/" aria-label="WorkPilot AI home">
            <Logo />
          </Link>
          <ThemeToggle />
        </header>
        <main className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center py-10">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-muted-foreground">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>}
        </main>
        <p className="text-xs text-muted-foreground">© {new Date().getFullYear()} WorkPilot AI</p>
      </div>
      <aside className="relative hidden overflow-hidden border-l bg-[#0B1020] text-white lg:flex lg:flex-col lg:justify-center lg:px-12">
        <div className="pointer-events-none absolute -top-32 -right-32 size-[420px] rounded-full bg-[#635BFF]/30 blur-3xl" />
        <div className="relative">
          <p className="text-xs font-medium tracking-[0.18em] text-[#C7C4FF] uppercase">Automate Work. Connect People. Deliver Faster.</p>
          <h2 className="mt-4 text-3xl leading-tight font-semibold tracking-tight">Your work. Connected. Automated.</h2>
          <ul className="mt-10 space-y-6">
            {points.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-4">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-white/10 ring-1 ring-white/10">
                  <Icon className="size-4 text-[#C7C4FF]" />
                </span>
                <span>
                  <span className="block text-sm font-medium">{title}</span>
                  <span className="mt-0.5 block text-sm text-slate-400">{text}</span>
                </span>
              </li>
            ))}
          </ul>
          <div className="mt-12 rounded-xl bg-white/5 p-4 ring-1 ring-white/10">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Sprint progress</span>
              <span className="text-[#C7C4FF]">Illustration</span>
            </div>
            <div className="mt-3 space-y-2.5">
              {[78, 52, 91].map((w, i) => (
                <div key={i} className="h-2 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-[#635BFF] to-[#8B85FF]" style={{ width: `${w}%` }} />
                </div>
              ))}
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}
