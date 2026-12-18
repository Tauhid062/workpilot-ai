import { Gauge } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { DemoModeNotice } from '@/components/ai/ai-bits'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useAIStatus, useAIUsage } from '@/features/ai/api'
import { FEATURE_LABELS } from '@/features/ai/labels'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'

const n = (v: number | null | undefined) => (v ?? 0).toLocaleString()

export function AIUsagePage() {
  const { orgId } = useWorkspaceInfo()
  const q = useAIUsage(orgId)
  const status = useAIStatus(orgId)
  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-10 w-60" /><div className="grid gap-4 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div><Skeleton className="h-64" /></div>
  if (q.isError) return <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  const d = q.data!
  const tokens = d.totals.input_tokens + d.totals.output_tokens
  const rows = d.by_feature.map((f) => ({ name: FEATURE_LABELS[f.feature] ?? f.feature, tokens: (f.input_tokens ?? 0) + (f.output_tokens ?? 0), calls: f.calls }))
  const since = new Date(d.since).toLocaleDateString(undefined, { month: 'long', day: 'numeric' })
  return (
    <div>
      <PageHeader title="AI usage" description={`This month, since ${since}. Demo calls use no tokens.`} />
      <DemoModeNotice orgId={orgId} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Calls" value={n(d.totals.calls)} sub={`${n(d.totals.demo)} in demo mode`} />
        <Kpi label="Failed calls" value={n(d.totals.failed)} sub="Errors are recorded, never hidden" />
        <Kpi label="Tokens" value={n(tokens)} sub={`${n(d.totals.input_tokens)} in · ${n(d.totals.output_tokens)} out`} />
        <Kpi label="Monthly limit" value={d.limit ? n(d.limit) : 'None'} sub={d.limit ? `${Math.min(100, Math.round((tokens / d.limit) * 100))}% used` : status.data?.model ? `Model: ${status.data.model}` : 'No limit set'} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Tokens by feature</CardTitle></CardHeader>
          <CardContent className="h-64 pt-0">
            {rows.length === 0 ? (
              <EmptyState icon={Gauge} title="No AI calls this month" className="py-8" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ left: -10, right: 8 }}>
                  <CartesianGrid vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="name" tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={11} stroke="var(--muted-foreground)" />
                  <Tooltip cursor={{ fill: 'var(--muted)' }} contentStyle={{ background: 'var(--popover)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }} labelStyle={{ color: 'var(--foreground)' }} />
                  <Bar dataKey="tokens" name="Tokens" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={36} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>By person</CardTitle><CardDescription>Top 20 this month</CardDescription></CardHeader>
          <CardContent className="pt-0">
            {d.by_user.length === 0 ? (
              <p className="py-4 text-sm text-muted-foreground">No one has used AI features this month.</p>
            ) : (
              <Table>
                <TableHeader><TableRow><TableHead>Person</TableHead><TableHead className="text-right">Calls</TableHead><TableHead className="text-right">Tokens</TableHead></TableRow></TableHeader>
                <TableBody>
                  {d.by_user.map((u) => (
                    <TableRow key={u.user__id}><TableCell>{u.user__full_name}</TableCell><TableCell className="text-right tabular-nums">{n(u.calls)}</TableCell><TableCell className="text-right tabular-nums">{n(u.tokens)}</TableCell></TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function Kpi({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <Card>
      <CardContent>
        <p className="text-[13px] text-muted-foreground">{label}</p>
        <p className="mt-2 text-2xl font-semibold tabular-nums">{value}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>
      </CardContent>
    </Card>
  )
}
