import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { NotificationSettingsPage } from '@/pages/settings/notifications'
import { jsonResponse, renderRoute } from '@/test/utils'
import { BillingPage } from './billing'
import { BugsPage } from './bugs'
import { InvoiceDetailPage } from './invoices'
import { ProposalDetailPage } from './proposals'

const ws = vi.hoisted(() => ({ isClient: false, perms: [] as string[] }))
vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({
    orgId: 'org1', isClient: ws.isClient, permissions: ws.perms, can: (p: string) => ws.perms.includes(p),
    workspace: { organization: { name: 'Acme' } },
  }),
  workspaceKeys: { all: ['workspaces'] },
}))

type Handler = (body: unknown, url: URL) => [unknown, number?]
let routes: Record<string, Handler>
let calls: { method: string; path: string; body: unknown }[]
beforeEach(() => {
  calls = []
  routes = {}
  ws.isClient = false
  ws.perms = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url, 'http://x')
    const path = u.pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    const h = routes[`${method} ${path}`]
    if (!h) return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
    const [res, status] = h(body, u)
    return jsonResponse(res, status)
  }))
})
afterEach(() => vi.unstubAllGlobals())

const client = { id: 'c1', name: 'Globex' }
const invoice = {
  id: 'i1', number: 'INV-0001', client, project: null, proposal: null, proposal_number: null, issue_date: '2026-12-01',
  due_date: '2026-12-31', currency: 'USD', status: 'sent', discount_type: 'percent', discount_value: '0', tax_rate: '0',
  subtotal: '500.00', discount_total: '0.00', tax_total: '0.00', total: '500.00', amount_paid: '0.00', balance_due: '500.00',
  sent_at: '2026-12-01T00:00:00Z', paid_at: null, has_simulated_payments: false, created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z', notes: '', terms: '', items: [{ id: 'l1', description: 'Design', quantity: '1', unit_price: '500.00', amount: '500.00' }], payments: [],
}
const summary = { by_currency: {}, overdue_count: 0, payments_mode: 'simulated' }

describe('invoice detail', () => {
  it('labels a test payment as simulated and calls the simulate endpoint', async () => {
    ws.perms = ['invoices.view']
    let paid = false
    routes['GET /invoices/summary/'] = () => [summary]
    routes['GET /invoices/i1/'] = () => [paid
      ? { ...invoice, status: 'paid', amount_paid: '500.00', balance_due: '0.00', has_simulated_payments: true,
          payments: [{ id: 'p1', amount: '500.00', method: 'simulated', method_label: 'Test payment', reference: '', paid_at: '2026-12-18', note: '', is_simulated: true, recorded_by: null, created_at: '2026-12-18T00:00:00Z' }] }
      : invoice]
    routes['POST /invoices/i1/simulate-payment/'] = () => { paid = true; return [{}] }
    renderRoute(<InvoiceDetailPage />, { path: '/app/invoices/:invoiceId', initial: '/app/invoices/i1' })
    await userEvent.click(await screen.findByRole('button', { name: /Pay \(test mode\)/ }))
    expect(screen.getByText(/No money moves and no card is charged/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Make test payment' }))
    expect(await screen.findByText('Test payment, no money moved')).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'POST' && c.path === '/invoices/i1/simulate-payment/')).toBe(true)
    // A client can't record a manual payment.
    expect(screen.queryByRole('button', { name: 'Record payment' })).not.toBeInTheDocument()
  })

  it('shows no test-pay button when payments are not in test mode', async () => {
    ws.perms = ['invoices.view', 'invoices.manage']
    routes['GET /invoices/summary/'] = () => [{ ...summary, payments_mode: 'off' }]
    routes['GET /invoices/i1/'] = () => [invoice]
    renderRoute(<InvoiceDetailPage />, { path: '/app/invoices/:invoiceId', initial: '/app/invoices/i1' })
    expect(await screen.findByRole('button', { name: 'Record payment' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Pay \(test mode\)/ })).not.toBeInTheDocument()
  })
})

const proposal = {
  id: 'pr1', number: 'PRO-0001', client, project: null, requirement: null, requirement_title: null, title: 'Website rebuild',
  summary: 'A new marketing site.', scope: 'Design and build.', deliverables: [], timeline: [],
  pricing: [{ description: 'Build', quantity: '1', unit_price: '2000.00', amount: '2000.00' }], currency: 'USD', total: '2000.00',
  terms: '', valid_until: null, status: 'sent', sent_at: '2026-12-10T00:00:00Z', decided_at: null, decided_by: null, client_note: '',
  ai_generated: false, provider: '', model_name: '', is_demo: false, created_at: '2026-12-10T00:00:00Z', updated_at: '2026-12-10T00:00:00Z',
}

describe('proposal detail', () => {
  it('lets a client accept with a note', async () => {
    ws.isClient = true
    ws.perms = ['proposals.view']
    routes['GET /proposals/pr1/'] = () => [proposal]
    routes['POST /proposals/pr1/decide/'] = () => [{ ...proposal, status: 'accepted' }]
    renderRoute(<ProposalDetailPage />, { path: '/app/portal/proposals/:proposalId', initial: '/app/portal/proposals/pr1' })
    await userEvent.click(await screen.findByRole('button', { name: /Accept/ }))
    await userEvent.type(screen.getByLabelText(/Note/), 'Go ahead')
    await userEvent.click(screen.getByRole('button', { name: 'Accept proposal' }))
    await waitFor(() => expect(calls.find((c) => c.path === '/proposals/pr1/decide/')?.body).toEqual({ accept: true, note: 'Go ahead' }))
  })

  it('gives the team no accept button', async () => {
    ws.perms = ['proposals.view', 'proposals.manage']
    routes['GET /proposals/pr1/'] = () => [proposal]
    renderRoute(<ProposalDetailPage />, { path: '/app/proposals/:proposalId', initial: '/app/proposals/pr1' })
    expect(await screen.findByText('Website rebuild')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Accept$/ })).not.toBeInTheDocument()
  })
})

const limits = { members: 3, projects: 5, active_workflows: 2, ai_tokens: 50000 }
const plan = (code: string, name: string, price: string | null, selfServe = true) =>
  ({ code, name, price, currency: 'USD', self_serve: selfServe, limits, features: [], blurb: '' })

describe('billing', () => {
  it('says a plan switch is a simulated charge and posts the new plan', async () => {
    ws.perms = ['billing.manage']
    routes['GET /billing/'] = () => [{
      plan: 'free', plan_name: 'Free', limits, features: [], usage: { members: 1, projects: 2, active_workflows: 0, ai_tokens: 100 },
      period: { start: '2026-12-01', end: '2026-12-31' }, is_simulated: true, payments_mode: 'simulated',
      plans: [plan('free', 'Free', '0'), plan('freelancer', 'Freelancer', '12.00'), plan('enterprise', 'Enterprise', null, false)], feature_labels: {},
    }]
    routes['GET /billing/history/'] = () => [[]]
    routes['POST /billing/change-plan/'] = () => [{}]
    renderRoute(<BillingPage />)
    expect(await screen.findByText(/no money moves/i)).toBeInTheDocument()
    expect(screen.getByText('Set up by the WorkPilot AI team.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Switch to Freelancer' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText(/simulated/i)).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Switch to Freelancer' }))
    await waitFor(() => expect(calls.find((c) => c.path === '/billing/change-plan/')?.body).toEqual({ plan: 'freelancer' }))
  })
})

const bug = {
  id: 'b1', code: 'BUG-1', number: 1, project: { id: 'p1', name: 'Atlas', color: '#888', key: 'ATL' }, task: null, task_code: null,
  title: 'Login button does nothing', description: '', steps_to_reproduce: '', expected_result: '', actual_result: '', environment: '',
  severity: 'high', priority: 'high', status: 'open', reporter: { id: 'u1', full_name: 'Rafi', email: '', avatar: null }, assignee: null,
  resolution: '', duplicate_of: null, duplicate_of_code: null, test_cases: [], fixed_at: null, closed_at: null, attachment_count: 0,
  allowed_statuses: ['in_progress', 'fixed'], can_edit: true, created_at: '2026-12-17T00:00:00Z', updated_at: '2026-12-17T00:00:00Z',
}

describe('bugs', () => {
  it('moves a bug to fixed with a resolution note', async () => {
    ws.perms = ['bugs.report']
    routes['GET /bugs/'] = () => [{ count: 1, next: null, previous: null, results: [bug] }]
    routes['GET /bugs/b1/'] = () => [{ ...bug, attachments: [], activity: [] }]
    routes['POST /bugs/b1/status/'] = () => [{ ...bug, status: 'fixed', attachments: [], activity: [] }]
    routes['GET /projects/'] = () => [{ count: 0, next: null, previous: null, results: [] }]
    routes['GET /members/'] = () => [{ count: 0, next: null, previous: null, results: [] }]
    renderRoute(<BugsPage />, { path: '/app/bugs', initial: '/app/bugs?bug=b1' })
    const note = await screen.findByLabelText(/Note \(optional\)/)
    await userEvent.type(note, 'Missing handler')
    await userEvent.click(screen.getByRole('button', { name: /Move to fixed/ }))
    await waitFor(() => expect(calls.find((c) => c.path === '/bugs/b1/status/')?.body).toEqual({ status: 'fixed', resolution: 'Missing handler' }))
  })
})

describe('bug report AI help', () => {
  it('shows the demo label and copies the suggestion into the form', async () => {
    ws.perms = ['bugs.report']
    routes['GET /bugs/'] = () => [{ count: 0, next: null, previous: null, results: [] }]
    routes['GET /projects/'] = () => [{ count: 1, next: null, previous: null, results: [{ id: 'p1', name: 'Atlas' }] }]
    routes['POST /bugs/assist/'] = () => [{
      suggestion: { title: 'Login button does nothing on Safari', description: '', steps_to_reproduce: ['Open the login page', 'Press Sign in'],
        expected_result: 'You are signed in', actual_result: 'Nothing happens', severity: 'critical', severity_reason: 'Nobody can sign in.',
        missing_information: ['Safari version'], test_cases: [] },
      similar: [{ id: 'b9', code: 'ATL-B9', title: 'Sign in stuck', status: 'open', score: 0.7 }],
      provider: 'demo', model_name: 'demo', is_demo: true,
    }]
    routes['POST /bugs/'] = (body) => [{ ...bug, ...(body as object), id: 'b2', code: 'ATL-B2' }]
    routes['GET /bugs/b2/'] = () => [{ ...bug, id: 'b2', attachments: [], activity: [] }]
    renderRoute(<BugsPage />, { path: '/app/bugs', initial: '/app/bugs' })
    await userEvent.click(await screen.findByRole('button', { name: /Report a bug/ }))
    await screen.findByRole('option', { name: 'Atlas' })
    await userEvent.selectOptions(screen.getByLabelText('Project'), 'p1')
    await userEvent.type(screen.getByLabelText('Title'), 'Login broken')
    await userEvent.click(screen.getByRole('button', { name: /Improve with AI/ }))
    expect(await screen.findByText('Demo mode')).toBeInTheDocument()
    expect(screen.getByText(/ATL-B9/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Use this in the form' }))
    expect(screen.getByLabelText('Title')).toHaveValue('Login button does nothing on Safari')
    await userEvent.click(screen.getByRole('button', { name: 'Report bug' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.path === '/bugs/')?.body).toMatchObject({
      title: 'Login button does nothing on Safari', severity: 'critical', steps_to_reproduce: '1. Open the login page\n2. Press Sign in',
    }))
  })
})

describe('notification settings', () => {
  it('saves one row when a box is ticked', async () => {
    routes['GET /notifications/preferences/'] = () => [[{ kind: 'invoice_overdue', label: 'Invoice overdue', in_app: true, email: false }]]
    routes['PUT /notifications/preferences/'] = () => [[{ kind: 'invoice_overdue', label: 'Invoice overdue', in_app: true, email: true }]]
    renderRoute(<NotificationSettingsPage />)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Invoice overdue by email' }))
    await waitFor(() => expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ preferences: [{ kind: 'invoice_overdue', in_app: true, email: true }] }))
  })
})
