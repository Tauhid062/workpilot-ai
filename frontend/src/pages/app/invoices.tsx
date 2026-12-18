import { ArrowLeft, CreditCard, Download, FlaskConical, Plus, Receipt, Send, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { useClients } from '@/features/clients/api'
import { useInvoiceCheckout } from '@/features/integrations/api'
import { type PaymentInput, useDeleteInvoice, useDeletePayment, useInvoice, useInvoiceAction, useInvoices, useInvoiceSummary, useSaveInvoice } from '@/features/finance/api'
import { INVOICE_STATUS, PAYMENT_METHODS, invoicePath } from '@/features/finance/labels'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { addDays, formatDay, toDay, today } from '@/lib/dates'
import { downloadFile } from '@/lib/download'
import { errorMessage } from '@/lib/errors'
import { redirectTo } from '@/lib/redirect'
import { formatMoney } from '@/lib/money'
import { ApiError } from '@/services/api'
import type { InvoiceDetail, InvoiceInput } from '@/types/finance'

export function TestModeNote({ className = '' }: { className?: string }) {
  return (
    <p className={`flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2 text-[13px] text-warning ${className}`}>
      <FlaskConical className="mt-0.5 size-4 shrink-0" />
      <span>Payments are in test mode. A test payment marks the invoice paid in WorkPilot AI, but no money moves and no card is charged.</span>
    </p>
  )
}

export function InvoicesPage() {
  const { orgId, can, isClient } = useWorkspaceInfo()
  const navigate = useNavigate()
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const invoices = useInvoices(orgId, { status: status || undefined, page })
  const summary = useInvoiceSummary(orgId)
  const manage = can('invoices.manage')
  const totals = Object.entries(summary.data?.by_currency ?? {})

  return (
    <div>
      <PageHeader
        title="Invoices"
        description={isClient ? 'Invoices sent to you.' : 'Bill clients, record payments and keep track of what is owed.'}
        actions={manage && <Button onClick={() => setCreating(true)}><Plus /> New invoice</Button>}
      />
      {summary.data?.payments_mode === 'simulated' && <TestModeNote className="mb-4" />}

      {totals.length > 0 && (
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          {totals.map(([cur, t]) => (
            <Card key={cur}>
              <CardContent className="grid grid-cols-3 gap-2 py-4 text-sm">
                <div><p className="text-xs text-muted-foreground">Billed ({cur})</p><p className="font-semibold">{formatMoney(t.total, cur)}</p></div>
                <div><p className="text-xs text-muted-foreground">Paid</p><p className="font-semibold">{formatMoney(t.paid, cur)}</p></div>
                <div><p className="text-xs text-muted-foreground">Still owed</p><p className="font-semibold">{formatMoney(t.due, cur)}</p></div>
              </CardContent>
            </Card>
          ))}
          {summary.data!.overdue_count > 0 && (
            <Card><CardContent className="py-4 text-sm"><p className="text-xs text-muted-foreground">Overdue</p><p className="font-semibold text-destructive">{summary.data!.overdue_count} invoice{summary.data!.overdue_count === 1 ? '' : 's'}</p></CardContent></Card>
          )}
        </div>
      )}

      <div className="mb-3 flex gap-2">
        <NativeSelect aria-label="Status" className="w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All statuses</option>
          {Object.entries(INVOICE_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </NativeSelect>
      </div>

      <Card>
        <CardContent className="p-0">
          {invoices.isLoading ? (
            <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
          ) : invoices.isError ? (
            <ErrorState message={errorMessage(invoices.error)} onRetry={() => invoices.refetch()} />
          ) : invoices.data!.results.length === 0 ? (
            <EmptyState icon={Receipt} title="No invoices" description={manage ? 'Create one, or turn an accepted proposal into an invoice.' : 'Nothing has been billed yet.'} className="py-12" />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Invoice</TableHead>
                  {!isClient && <TableHead>Client</TableHead>}
                  <TableHead>Due</TableHead>
                  <TableHead className="text-right">Total</TableHead>
                  <TableHead className="text-right">Balance</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {invoices.data!.results.map((inv) => (
                  <TableRow key={inv.id} className="cursor-pointer" onClick={() => navigate(invoicePath(isClient, inv.id))}>
                    <TableCell><Link to={invoicePath(isClient, inv.id)} className="font-medium" onClick={(e) => e.stopPropagation()}>{inv.number}</Link></TableCell>
                    {!isClient && <TableCell>{inv.client.name}</TableCell>}
                    <TableCell className="text-muted-foreground">{formatDay(inv.due_date, { dateStyle: 'medium' })}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatMoney(inv.total, inv.currency)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatMoney(inv.balance_due, inv.currency)}</TableCell>
                    <TableCell className="space-x-1">
                      <Badge variant={INVOICE_STATUS[inv.status].tone}>{INVOICE_STATUS[inv.status].label}</Badge>
                      {inv.has_simulated_payments && <Badge variant="outline">Test payment</Badge>}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {invoices.data && <Pagination page={page} count={invoices.data.count} onPage={setPage} />}
      {creating && <NewInvoiceDialog orgId={orgId} onClose={() => setCreating(false)} onCreated={(id) => navigate(`/app/invoices/${id}`)} />}
    </div>
  )
}

type Row = { description: string; quantity: string; unit_price: string }

function NewInvoiceDialog({ orgId, onClose, onCreated }: { orgId: string; onClose: () => void; onCreated: (id: string) => void }) {
  const clients = useClients(orgId, { page_size: 100 })
  const [form, setForm] = useState<Omit<InvoiceInput, 'items'>>(() => ({ client: '', project: null, due_date: toDay(addDays(new Date(), 14)), currency: 'USD', tax_rate: '0', discount_type: 'percent', discount_value: '0' }))
  const projects = useProjects(orgId, { page_size: 100, client: form.client || undefined })
  const [rows, setRows] = useState<Row[]>([{ description: '', quantity: '1', unit_price: '' }])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const save = useSaveInvoice(orgId)
  const subtotal = rows.reduce((s, r) => s + Number(r.quantity || 0) * Number(r.unit_price || 0), 0)

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    save.mutate({ body: { ...form, project: form.project || null, items: rows.filter((r) => r.description.trim()) } }, {
      onSuccess: (inv) => { toast.success(`${inv.number} saved as a draft`); onCreated(inv.id) },
      onError: (err) => {
        const f = err instanceof ApiError ? err.fieldErrors() : {}
        setErrors(f)
        toast.error(f.items ?? errorMessage(err))
      },
    })
  }
  const setRow = (i: number, k: keyof Row, v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>New invoice</DialogTitle>
          <DialogDescription>It starts as a draft. Nothing reaches the client until you send it.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="inv-client" label="Client" error={errors.client}>
              <NativeSelect id="inv-client" required value={form.client} onChange={(e) => setForm({ ...form, client: e.target.value, project: null })}>
                <option value="">Choose a client</option>
                {clients.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="inv-project" label="Project (optional)">
              <NativeSelect id="inv-project" value={form.project ?? ''} onChange={(e) => setForm({ ...form, project: e.target.value || null })}>
                <option value="">No project</option>
                {projects.data?.results.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="inv-due" label="Due date" error={errors.due_date}>
              <Input id="inv-due" type="date" min={today()} value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField id="inv-currency" label="Currency" error={errors.currency}>
                <Input id="inv-currency" maxLength={3} value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })} />
              </FormField>
              <FormField id="inv-tax" label="Tax %" error={errors.tax_rate}>
                <Input id="inv-tax" type="number" min="0" max="100" step="0.01" value={form.tax_rate} onChange={(e) => setForm({ ...form, tax_rate: e.target.value })} />
              </FormField>
            </div>
          </div>

          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Line items</legend>
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_5rem_7rem_2rem] items-center gap-2">
                <Input aria-label={`Item ${i + 1} description`} placeholder="Description" value={r.description} onChange={(e) => setRow(i, 'description', e.target.value)} />
                <Input aria-label={`Item ${i + 1} quantity`} type="number" min="0.01" step="0.01" value={r.quantity} onChange={(e) => setRow(i, 'quantity', e.target.value)} />
                <Input aria-label={`Item ${i + 1} unit price`} type="number" min="0" step="0.01" placeholder="Price" value={r.unit_price} onChange={(e) => setRow(i, 'unit_price', e.target.value)} />
                <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remove item ${i + 1}`} disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, j) => j !== i))}><X /></Button>
              </div>
            ))}
            <div className="flex items-center justify-between">
              <Button type="button" variant="outline" size="sm" onClick={() => setRows([...rows, { description: '', quantity: '1', unit_price: '' }])}><Plus /> Add item</Button>
              <span className="text-sm text-muted-foreground">Subtotal {formatMoney(subtotal, form.currency || 'USD')}</span>
            </div>
          </fieldset>
          <FormField id="inv-notes" label="Notes for the client"><Textarea id="inv-notes" rows={2} value={form.notes ?? ''} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save draft'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function InvoiceDetailPage() {
  const { invoiceId } = useParams()
  const { orgId, can } = useWorkspaceInfo()
  const navigate = useNavigate()
  const invoice = useInvoice(orgId, invoiceId)
  const summary = useInvoiceSummary(orgId)
  const act = useInvoiceAction(orgId)
  const remove = useDeleteInvoice(orgId)
  const removePayment = useDeletePayment(orgId)
  const [paying, setPaying] = useState(false)
  const checkout = useInvoiceCheckout(orgId)
  const [params] = useSearchParams()
  const checkoutState = params.get('checkout')
  const manage = can('invoices.manage')

  if (invoice.isLoading) return <Skeleton className="h-96" />
  if (invoice.isError || !invoice.data) return <ErrorState message={errorMessage(invoice.error)} onRetry={() => invoice.refetch()} />
  const inv = invoice.data
  const open = ['sent', 'partially_paid', 'overdue'].includes(inv.status) && Number(inv.balance_due) > 0
  const testMode = summary.data?.payments_mode === 'simulated'
  const cardMode = summary.data?.payments_mode === 'stripe'
  const payByCard = () =>
    checkout.mutateAsync(inv.id).then(
      (r) => redirectTo(r.checkout_url),
      (err) => toast.error(errorMessage(err)),
    )

  const run = (action: 'send' | 'cancel' | 'simulate-payment', done: string, body?: unknown) =>
    act.mutateAsync({ id: inv.id, action, body }).then(
      () => toast.success(done),
      (err) => { toast.error(errorMessage(err)); throw err },
    )

  return (
    <div>
      <Button variant="ghost" size="sm" className="mb-2 -ml-2" asChild><Link to="/app/invoices"><ArrowLeft /> Invoices</Link></Button>
      <PageHeader
        title={`Invoice ${inv.number}`}
        description={<>{inv.client.name}{inv.project && ` · ${inv.project.name}`}{inv.proposal_number && ` · from proposal ${inv.proposal_number}`}</>}
        actions={
          <>
            <Button variant="outline" onClick={() => downloadFile(`/organizations/${orgId}/invoices/${inv.id}/pdf/`, `${inv.number}.pdf`).catch((e) => toast.error(errorMessage(e)))}>
              <Download /> PDF
            </Button>
            {manage && inv.status === 'draft' && (
              <ConfirmDialog
                trigger={<Button><Send /> Send to client</Button>}
                title={`Send ${inv.number}?`}
                description={`${inv.client.name} will see it in their portal and portal users get an email.`}
                confirmLabel="Send"
                destructive={false}
                onConfirm={() => run('send', 'Invoice sent')}
              />
            )}
            {manage && open && <Button variant="outline" onClick={() => setPaying(true)}>Record payment</Button>}
            {cardMode && open && (
              <Button onClick={payByCard} loading={checkout.isPending}><CreditCard /> Pay by card</Button>
            )}
            {testMode && open && (
              <ConfirmDialog
                trigger={<Button variant="outline"><FlaskConical /> Pay (test mode)</Button>}
                title="Make a test payment?"
                description={`This records a simulated payment of ${formatMoney(inv.balance_due, inv.currency)}. No money moves and no card is charged. It is labelled as a test payment everywhere.`}
                confirmLabel="Make test payment"
                destructive={false}
                onConfirm={() => run('simulate-payment', 'Test payment recorded. No money moved.')}
              />
            )}
            {manage && inv.status !== 'draft' && inv.status !== 'cancelled' && inv.status !== 'paid' && Number(inv.amount_paid) === 0 && (
              <ConfirmDialog
                trigger={<Button variant="ghost">Cancel invoice</Button>}
                title={`Cancel ${inv.number}?`}
                description="The client will no longer be asked to pay it."
                confirmLabel="Cancel invoice"
                onConfirm={() => run('cancel', 'Invoice cancelled')}
              />
            )}
            {manage && inv.status === 'draft' && (
              <ConfirmDialog
                trigger={<Button variant="ghost" size="icon" aria-label="Delete draft"><Trash2 /></Button>}
                title={`Delete draft ${inv.number}?`}
                description="The draft is removed. This can't be undone."
                confirmLabel="Delete"
                onConfirm={() => remove.mutateAsync(inv.id).then(() => { toast.success('Draft deleted'); navigate('/app/invoices') }, (e) => { toast.error(errorMessage(e)); throw e })}
              />
            )}
          </>
        }
      />
      {testMode && open && <TestModeNote className="mb-4" />}
      {checkoutState === 'done' && (
        <p role="status" className="mb-4 rounded-md border bg-muted/40 p-3 text-sm">
          Thanks. Stripe is processing the card payment. It shows here once Stripe confirms it, which can take a minute.
        </p>
      )}
      {checkoutState === 'cancelled' && (
        <p role="status" className="mb-4 rounded-md border bg-muted/40 p-3 text-sm">Card payment cancelled. Nothing was charged.</p>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Items</CardTitle>
            <Badge variant={INVOICE_STATUS[inv.status].tone}>{INVOICE_STATUS[inv.status].label}</Badge>
          </CardHeader>
          <CardContent className="pt-0">
            <Table>
              <TableHeader><TableRow><TableHead>Description</TableHead><TableHead className="text-right">Qty</TableHead><TableHead className="text-right">Price</TableHead><TableHead className="text-right">Amount</TableHead></TableRow></TableHeader>
              <TableBody>
                {inv.items.map((it) => (
                  <TableRow key={it.id}>
                    <TableCell>{it.description}</TableCell>
                    <TableCell className="text-right tabular-nums">{Number(it.quantity)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatMoney(it.unit_price, inv.currency)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatMoney(it.amount, inv.currency)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Totals inv={inv} />
            {inv.notes && <p className="mt-4 text-sm whitespace-pre-wrap text-muted-foreground">{inv.notes}</p>}
          </CardContent>
        </Card>
        <div className="space-y-4">
          <Card>
            <CardContent className="grid gap-2 py-4 text-sm">
              <div className="flex justify-between"><span className="text-muted-foreground">Issued</span><span>{formatDay(inv.issue_date, { dateStyle: 'medium' })}</span></div>
              <div className="flex justify-between"><span className="text-muted-foreground">Due</span><span>{formatDay(inv.due_date, { dateStyle: 'medium' })}</span></div>
              <div className="flex justify-between font-medium"><span>Balance due</span><span>{formatMoney(inv.balance_due, inv.currency)}</span></div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Payments</CardTitle></CardHeader>
            <CardContent className="pt-0">
              {inv.payments.length === 0 ? (
                <p className="text-sm text-muted-foreground">No payments yet.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {inv.payments.map((p) => (
                    <li key={p.id} className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-medium">{formatMoney(p.amount, inv.currency)} {p.is_simulated && <Badge variant="warning" className="ml-1">Test payment, no money moved</Badge>}</p>
                        <p className="text-xs text-muted-foreground">{p.method_label} · {formatDay(p.paid_at.slice(0, 10), { dateStyle: 'medium' })}{p.reference && ` · ${p.reference}`}</p>
                      </div>
                      {manage && (
                        <ConfirmDialog
                          trigger={<Button variant="ghost" size="icon-sm" aria-label="Remove payment"><Trash2 /></Button>}
                          title="Remove this payment?"
                          description="The invoice balance goes back up by this amount."
                          confirmLabel="Remove"
                          onConfirm={() => removePayment.mutateAsync({ invoice: inv.id, payment: p.id }).then(() => toast.success('Payment removed'), (e) => { toast.error(errorMessage(e)); throw e })}
                        />
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
      {paying && <PaymentDialog orgId={orgId} inv={inv} onClose={() => setPaying(false)} />}
    </div>
  )
}

function Totals({ inv }: { inv: InvoiceDetail }) {
  const row = (label: string, value: string, strong = false) => (
    <div className={`flex justify-between ${strong ? 'font-semibold' : 'text-muted-foreground'}`}><span>{label}</span><span className="tabular-nums">{value}</span></div>
  )
  return (
    <div className="mt-3 ml-auto grid max-w-xs gap-1 text-sm">
      {row('Subtotal', formatMoney(inv.subtotal, inv.currency))}
      {Number(inv.discount_total) > 0 && row('Discount', `−${formatMoney(inv.discount_total, inv.currency)}`)}
      {Number(inv.tax_total) > 0 && row(`Tax (${Number(inv.tax_rate)}%)`, formatMoney(inv.tax_total, inv.currency))}
      {row('Total', formatMoney(inv.total, inv.currency), true)}
      {Number(inv.amount_paid) > 0 && row('Paid', formatMoney(inv.amount_paid, inv.currency))}
    </div>
  )
}

function PaymentDialog({ orgId, inv, onClose }: { orgId: string; inv: InvoiceDetail; onClose: () => void }) {
  const act = useInvoiceAction(orgId)
  const [form, setForm] = useState<PaymentInput>({ amount: inv.balance_due, method: 'bank_transfer', reference: '', note: '' })
  const [error, setError] = useState<Record<string, string>>({})
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    act.mutate({ id: inv.id, action: 'payments', body: form }, {
      onSuccess: () => { toast.success('Payment recorded'); onClose() },
      onError: (err) => { setError(err instanceof ApiError ? err.fieldErrors() : {}); toast.error(errorMessage(err)) },
    })
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record a payment</DialogTitle>
          <DialogDescription>For money you've actually received, such as a bank transfer. Card details are never stored.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <FormField id="pay-amount" label={`Amount (${inv.currency})`} error={error.amount}>
            <Input id="pay-amount" type="number" min="0.01" step="0.01" max={inv.balance_due} required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
          </FormField>
          <FormField id="pay-method" label="Method">
            <NativeSelect id="pay-method" value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value as PaymentInput['method'] })}>
              {PAYMENT_METHODS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </NativeSelect>
          </FormField>
          <FormField id="pay-ref" label="Reference (optional)"><Input id="pay-ref" value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} /></FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={act.isPending}>{act.isPending ? 'Saving…' : 'Record payment'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
