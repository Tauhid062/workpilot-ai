import { BarChart3, Download, FlaskConical } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { SEVERITY } from '@/features/finance/labels'
import { useAnalytics } from '@/features/insights/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { addDays, toDay, today } from '@/lib/dates'
import { downloadFile } from '@/lib/download'
import { errorMessage } from '@/lib/errors'
import { formatMoney } from '@/lib/money'
import { qs } from '@/services/api'
import type { BugSeverity, Money } from '@/types/finance'

const PRESETS = [
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
  { label: '12 months', days: 365 },
]

function moneyList(list: Money[]) {
  return list.length ? list.map((m) => formatMoney(m.amount, m.currency)).join(' · ') : 'None'
}

function moneyMap(map: Record<string, string>) {
  const e = Object.entries(map)
  return e.length ? e.map(([c, a]) => formatMoney(a, c)).join(' · ') : '—'
}

const pct = (v: number | null) => (v === null ? 'No data yet' : `${v}%`)

export function AnalyticsPage() {
  const { orgId } = useWorkspaceInfo()
  const [range, setRange] = useState(() => ({ from: toDay(addDays(new Date(), -89)), to: today() }))
  const [section, setSection] = useState('summary')
  const data = useAnalytics(orgId, range)
  const d = data.data
  const currencies = d ? Array.from(new Set(d.revenue.monthly.flatMap((m) => Object.keys(m.by_currency)))).sort() : []
  const [chosen, setChosen] = useState<string | null>(null)
  const currency = chosen && currencies.includes(chosen) ? chosen : currencies[0]
  const chart = d && currency ? d.revenue.monthly.map((m) => ({ month: m.month, amount: Number(m.by_currency[currency] ?? 0) })) : []

  const exportFile = (kind: 'csv' | 'pdf') => {
    const path = kind === 'csv'
      ? `/organizations/${orgId}/analytics/export-csv/${qs({ ...range, section })}`
      : `/organizations/${orgId}/analytics/export-pdf/${qs(range)}`
    const name = kind === 'csv' ? `analytics-${section}-${range.from}-${range.to}.csv` : `analytics-${range.from}-${range.to}.pdf`
    downloadFile(path, name).catch((e) => toast.error(errorMessage(e)))
  }

  return (
    <div>
      <PageHeader
        title="Analytics"
        description="Every number here is counted from your stored projects, tasks, bugs, invoices and payments. Money is never added up across currencies."
        actions={
          <>
            <NativeSelect aria-label="CSV section" className="w-36" value={section} onChange={(e) => setSection(e.target.value)}>
              <option value="summary">Summary</option>
              <option value="monthly">Monthly revenue</option>
              <option value="workload">Workload</option>
              <option value="clients">Clients</option>
            </NativeSelect>
            <Button variant="outline" onClick={() => exportFile('csv')}><Download /> CSV</Button>
            <Button variant="outline" onClick={() => exportFile('pdf')}><Download /> PDF</Button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-2">
        {PRESETS.map((p) => (
          <Button key={p.days} size="sm" variant="outline" onClick={() => setRange({ from: toDay(addDays(new Date(), -(p.days - 1))), to: today() })}>Last {p.label}</Button>
        ))}
        <label className="ml-2 text-xs text-muted-foreground">From
          <Input type="date" aria-label="From" className="mt-1 w-40" value={range.from} max={range.to} onChange={(e) => e.target.value && setRange({ ...range, from: e.target.value })} />
        </label>
        <label className="text-xs text-muted-foreground">To
          <Input type="date" aria-label="To" className="mt-1 w-40" value={range.to} min={range.from} onChange={(e) => e.target.value && setRange({ ...range, to: e.target.value })} />
        </label>
      </div>

      {data.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
      ) : data.isError || !d ? (
        <ErrorState message={errorMessage(data.error)} onRetry={() => data.refetch()} />
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Payments received" value={moneyList(d.revenue.received)} hint="Real payments only" />
            <Tile label="Still owed" value={moneyList(d.revenue.outstanding)} hint={`${d.revenue.outstanding_count} open invoice${d.revenue.outstanding_count === 1 ? '' : 's'}`} />
            <Tile label="Overdue" value={moneyList(d.revenue.overdue)} hint={`${d.revenue.overdue_count} invoice${d.revenue.overdue_count === 1 ? '' : 's'}`} />
            <Tile label="Invoiced in range" value={moneyList(d.revenue.invoiced)} hint={`${d.revenue.invoices_issued} issued`} />
          </div>
          {d.revenue.simulated_received.length > 0 && (
            <p className="flex items-center gap-2 text-[13px] text-muted-foreground">
              <FlaskConical className="size-4" /> Test-mode payments in this range ({moneyList(d.revenue.simulated_received)}) are left out of revenue. No money moved for them.
            </p>
          )}

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>Payments received by month{currency ? ` (${currency})` : ''}</CardTitle>
              {currencies.length > 1 && (
                <NativeSelect aria-label="Currency" className="w-24" value={currency} onChange={(e) => setChosen(e.target.value)}>
                  {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
                </NativeSelect>
              )}
            </CardHeader>
            <CardContent>
              {chart.length === 0 ? (
                <EmptyState icon={BarChart3} title="No payments in this range" description="Recorded payments show up here by month." />
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid vertical={false} stroke="var(--border)" />
                      <XAxis dataKey="month" tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" />
                      <YAxis tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" width={64} tickFormatter={(v: number) => formatMoney(v, currency!).replace(/\.00$/, '')} />
                      <Tooltip formatter={(v) => formatMoney(Number(v), currency!)} cursor={{ fill: 'var(--muted)' }} contentStyle={{ background: 'var(--popover)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }} labelStyle={{ color: 'var(--foreground)' }} />
                      <Bar dataKey="amount" name="Received" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={36} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Tasks completed" value={String(d.tasks.completed)} hint={`${d.tasks.created} created in range`} />
            <Tile label="Tasks on time" value={pct(d.tasks.on_time_rate)} hint={d.tasks.average_days_late !== null ? `Late ones ran ${d.tasks.average_days_late} days over on average` : 'Of tasks with a due date'} />
            <Tile label="Projects on time" value={pct(d.projects.on_time_rate)} hint={`${d.projects.completed} completed, ${d.projects.past_due_and_open} past due and open`} />
            <Tile label="Bugs" value={`${d.bugs.reported} reported · ${d.bugs.fixed} fixed`} hint={Object.entries(d.bugs.open_by_severity).filter(([, n]) => n).map(([s, n]) => `${n} ${SEVERITY[s as BugSeverity].label.toLowerCase()}`).join(', ') || 'No open bugs'} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Workload</CardTitle></CardHeader>
              <CardContent className="pt-0">
                {d.workload.length === 0 ? <p className="text-sm text-muted-foreground">No team members yet.</p> : (
                  <Table>
                    <TableHeader><TableRow><TableHead>Person</TableHead><TableHead className="text-right">Open</TableHead><TableHead className="text-right">Overdue</TableHead><TableHead className="text-right">Done in range</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {d.workload.map((w) => (
                        <TableRow key={w.user_id}><TableCell>{w.name}</TableCell><TableCell className="text-right">{w.open_tasks}</TableCell><TableCell className="text-right">{w.overdue_tasks}</TableCell><TableCell className="text-right">{w.completed}</TableCell></TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Clients</CardTitle></CardHeader>
              <CardContent className="pt-0">
                {d.clients.length === 0 ? <p className="text-sm text-muted-foreground">No client activity yet.</p> : (
                  <Table>
                    <TableHeader><TableRow><TableHead>Client</TableHead><TableHead className="text-right">Active projects</TableHead><TableHead className="text-right">Paid in range</TableHead><TableHead className="text-right">Owed</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {d.clients.map((c) => (
                        <TableRow key={c.client_id}><TableCell>{c.name}</TableCell><TableCell className="text-right">{c.active_projects}</TableCell><TableCell className="text-right">{moneyMap(c.paid_in_range)}</TableCell><TableCell className="text-right">{moneyMap(c.outstanding)}</TableCell></TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card>
      <CardContent className="py-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-1 text-lg font-semibold">{value}</p>
        {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  )
}
