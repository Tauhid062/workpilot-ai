import { Check, FlaskConical } from 'lucide-react'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { PageHeader } from '@/components/app/page-header'
import { ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBilling, useBillingHistory, useChangePlan } from '@/features/insights/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { formatDay } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import { formatMoney } from '@/lib/money'
import { cn, formatDate } from '@/lib/utils'
import type { LimitKey, Plan } from '@/types/finance'

const LIMIT_LABEL: Record<LimitKey, string> = {
  members: 'Team members',
  projects: 'Open projects',
  active_workflows: 'Active workflows',
  ai_tokens: 'AI tokens this month',
}

const fmt = (n: number) => n.toLocaleString()

export function BillingPage() {
  const { orgId } = useWorkspaceInfo()
  const billing = useBilling(orgId)
  const history = useBillingHistory(orgId)
  const change = useChangePlan(orgId)

  if (billing.isLoading) return <Skeleton className="h-96" />
  if (billing.isError || !billing.data) return <ErrorState message={errorMessage(billing.error)} onRetry={() => billing.refetch()} />
  const b = billing.data
  const simulated = b.payments_mode === 'simulated'

  const switchTo = (plan: Plan) =>
    change.mutateAsync(plan.code).then(
      () => toast.success(`You're on ${plan.name} now${simulated && Number(plan.price) > 0 ? '. Simulated charge, no money moved.' : '.'}`),
      (e) => { toast.error(errorMessage(e)); throw e },
    )

  return (
    <div>
      <PageHeader title="Plan and billing" description="Limits are checked on the server. When you reach one, WorkPilot AI tells you before anything is created." />
      {simulated && (
        <p className="mb-4 flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2 text-[13px] text-warning">
          <FlaskConical className="mt-0.5 size-4 shrink-0" />
          <span>Billing is in test mode. Plan changes are recorded as simulated charges: no card is asked for and no money moves.</span>
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>{b.plan_name} plan</CardTitle>
          <CardDescription>Current period {formatDay(b.period.start, { dateStyle: 'medium' })} to {formatDay(b.period.end, { dateStyle: 'medium' })}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 pt-0 sm:grid-cols-2 lg:grid-cols-4">
          {(Object.keys(LIMIT_LABEL) as LimitKey[]).map((k) => {
            const used = b.usage[k]
            const limit = b.limits[k]
            const share = limit ? Math.min(100, Math.round((used * 100) / limit)) : 0
            return (
              <div key={k}>
                <p className="text-xs text-muted-foreground">{LIMIT_LABEL[k]}</p>
                <p className="text-sm font-medium">{fmt(used)} {limit === null ? 'of unlimited' : `of ${fmt(limit)}`}</p>
                {limit !== null && (
                  <div className="mt-1.5 h-1.5 rounded-full bg-muted" role="meter" aria-label={LIMIT_LABEL[k]} aria-valuenow={used} aria-valuemin={0} aria-valuemax={limit}>
                    <div className={cn('h-full rounded-full', share >= 100 ? 'bg-destructive' : share >= 80 ? 'bg-warning' : 'bg-primary')} style={{ width: `${share}%` }} />
                  </div>
                )}
              </div>
            )
          })}
        </CardContent>
      </Card>

      <div className="mb-6 grid gap-3 md:grid-cols-3 xl:grid-cols-5">
        {b.plans.map((p) => {
          const current = p.code === b.plan
          return (
            <Card key={p.code} className={cn(current && 'border-primary')}>
              <CardHeader>
                <CardTitle className="flex items-center justify-between">{p.name}{current && <Badge>Current</Badge>}</CardTitle>
                <CardDescription>{p.price === null ? 'Custom price' : Number(p.price) === 0 ? 'Free' : `${formatMoney(p.price, p.currency)} a month`}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 pt-0 text-[13px]">
                <p className="text-muted-foreground">{p.blurb}</p>
                <ul className="space-y-1">
                  {(Object.keys(LIMIT_LABEL) as LimitKey[]).map((k) => (
                    <li key={k}>{p.limits[k] === null ? 'Unlimited' : fmt(p.limits[k]!)} {LIMIT_LABEL[k].toLowerCase()}</li>
                  ))}
                  {Object.entries(b.feature_labels).map(([f, label]) => (
                    <li key={f} className={cn(!p.features.includes(f) && 'text-muted-foreground line-through')}>{p.features.includes(f) && <Check className="mr-1 inline size-3" />}{label}</li>
                  ))}
                </ul>
                {current ? null : !p.self_serve ? (
                  <p className="text-xs text-muted-foreground">Set up by the WorkPilot AI team.</p>
                ) : (
                  <ConfirmDialog
                    trigger={<Button size="sm" variant="outline" className="w-full">Switch to {p.name}</Button>}
                    title={`Switch to ${p.name}?`}
                    description={
                      Number(p.price) > 0
                        ? simulated
                          ? `This records a simulated charge of ${formatMoney(p.price!, p.currency)} for the month. No card is asked for and no money moves.`
                          : 'Paid plans need a payment provider, which isn\'t set up here yet.'
                        : 'Your limits change straight away. If you use more than the new plan allows, the switch is refused.'
                    }
                    confirmLabel={`Switch to ${p.name}`}
                    destructive={false}
                    onConfirm={() => switchTo(p)}
                  />
                )}
              </CardContent>
            </Card>
          )
        })}
      </div>

      <Card>
        <CardHeader><CardTitle>Billing history</CardTitle></CardHeader>
        <CardContent className="pt-0">
          {history.isLoading ? <Skeleton className="h-20" /> : history.isError ? <ErrorState message={errorMessage(history.error)} onRetry={() => history.refetch()} /> : !history.data?.length ? (
            <p className="text-sm text-muted-foreground">No plan changes yet.</p>
          ) : (
            <Table>
              <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>What happened</TableHead><TableHead className="text-right">Amount</TableHead><TableHead /></TableRow></TableHeader>
              <TableBody>
                {history.data.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="text-muted-foreground">{formatDate(r.created_at)}</TableCell>
                    <TableCell>{r.description}</TableCell>
                    <TableCell className="text-right tabular-nums">{r.kind === 'charge' ? formatMoney(r.amount, r.currency) : ''}</TableCell>
                    <TableCell>{r.kind === 'charge' && r.is_simulated && <Badge variant="warning">Simulated, no money moved</Badge>}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
