import { Building2, FolderKanban, Sparkles, UserCheck, Users, UserPlus } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ROLE_LABELS } from '@/components/app/role-badge'
import { ErrorState } from '@/components/app/states'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useAdminOverview } from '@/features/admin/api'
import { errorMessage } from '@/lib/errors'
import type { RoleKey } from '@/types/api'

function Kpi({ icon: Icon, label, value, sub }: { icon: typeof Users; label: string; value: number; sub: string }) {
  return (
    <Card>
      <CardContent>
        <div className="flex items-center justify-between">
          <p className="text-[13px] text-muted-foreground">{label}</p>
          <Icon className="size-4 text-muted-foreground" />
        </div>
        <p className="mt-2 text-2xl font-semibold tabular-nums">{value.toLocaleString()}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>
      </CardContent>
    </Card>
  )
}

export function AdminOverviewPage() {
  const q = useAdminOverview()
  if (q.isLoading)
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
        <Skeleton className="h-72 sm:col-span-2 lg:col-span-4" />
      </div>
    )
  if (q.isError) return <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  const d = q.data!
  const series = d.signups_30d.map((p) => ({
    day: new Date(p.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
    count: p.count,
  }))

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi icon={Users} label="Users" value={d.users.total} sub={`${d.users.active} active`} />
        <Kpi icon={UserCheck} label="Verified emails" value={d.users.verified} sub={`of ${d.users.total} users`} />
        <Kpi icon={UserPlus} label="New in 30 days" value={d.users.new_30d} sub="Sign-ups" />
        <Kpi icon={Building2} label="Workspaces" value={d.organizations.total} sub={`${d.organizations.companies} companies · ${d.organizations.freelancers} freelancers`} />
        {d.projects_total !== null && <Kpi icon={FolderKanban} label="Projects" value={d.projects_total} sub="Across all workspaces" />}
        {d.ai_usage && (
          <Kpi
            icon={Sparkles}
            label="AI calls this month"
            value={d.ai_usage.calls}
            sub={`${(d.ai_usage.input_tokens + d.ai_usage.output_tokens).toLocaleString()} tokens · ${d.ai_usage.failed} failed · ${d.ai_usage.demo} demo`}
          />
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Sign-ups, last 30 days</CardTitle>
        </CardHeader>
        <CardContent className="h-64 pt-2">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={series} margin={{ left: -20, right: 8 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis dataKey="day" tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" interval="preserveStartEnd" minTickGap={24} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" />
              <Tooltip
                cursor={{ fill: 'var(--muted)' }}
                contentStyle={{ background: 'var(--popover)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: 'var(--foreground)' }}
              />
              <Bar dataKey="count" name="Sign-ups" fill="var(--primary)" radius={[4, 4, 0, 0]} maxBarSize={28} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Members by role</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm">
              {d.memberships_by_role.map((r) => (
                <li key={r.role} className="flex justify-between">
                  <span>{ROLE_LABELS[r.role as RoleKey] ?? r.name}</span>
                  <span className="tabular-nums text-muted-foreground">{r.count}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Workspaces by plan</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm">
              {d.organizations_by_plan.map((p) => (
                <li key={p.plan} className="flex justify-between capitalize">
                  <span>{p.plan}</span>
                  <span className="tabular-nums text-muted-foreground">{p.count}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Revenue</CardTitle>
            <CardDescription>No payment provider is connected, so there is no platform revenue to show.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between">Simulated plan charges <span className="tabular-nums text-muted-foreground">{d.simulated_plan_charges?.count ?? 0}</span></div>
            <div className="flex justify-between">Their list price <span className="tabular-nums text-muted-foreground">${d.simulated_plan_charges?.list_price_total_usd ?? '0.00'}</span></div>
            <p className="text-xs text-muted-foreground">Test mode only. No money moved for these.</p>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
