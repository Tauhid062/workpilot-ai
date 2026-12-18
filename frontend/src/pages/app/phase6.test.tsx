import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import { IntegrationsPage } from './integrations'
import { InvoiceDetailPage } from './invoices'
import { MessagesPage } from './messages'

const ws = vi.hoisted(() => ({ isClient: false, perms: [] as string[] }))
vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({
    orgId: 'org1', isClient: ws.isClient, permissions: ws.perms, can: (p: string) => ws.perms.includes(p),
    workspace: { organization: { name: 'Acme' } },
  }),
  workspaceKeys: { all: ['workspaces'] },
}))
const redirect = vi.hoisted(() => ({ to: vi.fn() }))
vi.mock('@/lib/redirect', () => ({ redirectTo: redirect.to }))

type Handler = (body: unknown, url: URL) => [unknown, number?]
let routes: Record<string, Handler>
let calls: { method: string; path: string; body: unknown }[]
beforeEach(() => {
  calls = []
  routes = { 'GET /projects/': () => [{ count: 1, next: null, previous: null, results: [{ id: 'p1', name: 'Website', key: 'WEB' }] }] }
  ws.isClient = false
  ws.perms = []
  redirect.to.mockReset()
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

const overview = (github: Record<string, unknown>) => ({
  github: {
    configured: false, connected: false, status: null, account_login: '', last_error: '', connected_at: null, webhooks_enabled: false,
    callback_url: 'http://localhost:8000/api/v1/integrations/github/callback/', webhook_url: '', repository_count: 0, ...github,
  },
  payments: { mode: 'simulated', webhook_url: 'http://localhost:8000/api/v1/integrations/stripe/webhook/' },
  email: { backend: 'console', delivers: false, from_email: 'noreply@workpilot.local', host: '' },
})

describe('integrations page', () => {
  beforeEach(() => {
    ws.perms = ['integrations.manage']
    routes['GET /calendar-feed/'] = () => [{ exists: false }]
  })

  it('says plainly when GitHub is not set up, and offers no connect button', async () => {
    routes['GET /integrations/'] = () => [overview({})]
    renderRoute(<IntegrationsPage />, { path: '/app/integrations', initial: '/app/integrations' })
    expect(await screen.findByText("GitHub isn't set up on this server yet.")).toBeInTheDocument()
    expect(screen.getByText('http://localhost:8000/api/v1/integrations/github/callback/')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Connect GitHub' })).not.toBeInTheDocument()
  })

  it('sends the user to GitHub to connect, using the URL the server signed', async () => {
    routes['GET /integrations/'] = () => [overview({ configured: true })]
    routes['POST /integrations/github/connect/'] = () => [{ authorize_url: 'https://github.com/login/oauth/authorize?state=abc' }]
    renderRoute(<IntegrationsPage />, { path: '/app/integrations', initial: '/app/integrations' })
    await userEvent.click(await screen.findByRole('button', { name: 'Connect GitHub' }))
    await waitFor(() => expect(redirect.to).toHaveBeenCalledWith('https://github.com/login/oauth/authorize?state=abc'))
  })
})

describe('messages', () => {
  it('shows a conversation and posts a reply', async () => {
    ws.perms = ['messages.use']
    const thread = {
      id: 't1', subject: 'Launch date', project: { id: 'p1', name: 'Website', key: 'WEB', client_name: 'Globex' },
      last_message_at: '2026-12-18T00:00:00Z', unread_count: 2, message_count: 1, created_at: '2026-12-18T00:00:00Z',
      last_message: { body: 'When do we go live?', author_name: 'Gina', created_at: '2026-12-18T00:00:00Z' },
    }
    const messages = [{ id: 'm1', body: 'When do we go live?', author: { id: 'u2', full_name: 'Gina' }, is_mine: false, author_is_client: true, created_at: '2026-12-18T00:00:00Z' }]
    routes['GET /message-threads/'] = () => [{ count: 1, next: null, previous: null, results: [thread] }]
    routes['GET /message-threads/t1/messages/'] = () => [messages]
    routes['POST /message-threads/t1/messages/'] = (b) => {
      const m = { id: 'm2', body: (b as { body: string }).body, author: { id: 'u1', full_name: 'Pat' }, is_mine: true, author_is_client: false, created_at: '2026-12-18T01:00:00Z' }
      messages.push(m)
      return [m, 201]
    }
    renderRoute(<MessagesPage />, { path: '/app/messages/:threadId', initial: '/app/messages/t1' })
    expect(await screen.findByLabelText('2 unread')).toBeInTheDocument()
    expect(await screen.findByText(/Gina \(client\)/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Message'), 'Friday the 20th')
    await userEvent.click(screen.getByRole('button', { name: /Send/ }))
    expect(await screen.findByText('Friday the 20th')).toBeInTheDocument()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ body: 'Friday the 20th' })
  })
})

describe('card payments', () => {
  const invoice = {
    id: 'i1', number: 'INV-0001', client: { id: 'c1', name: 'Globex' }, project: null, proposal: null, proposal_number: null,
    issue_date: '2026-12-01', due_date: '2026-12-31', currency: 'USD', status: 'sent', discount_type: 'percent', discount_value: '0',
    tax_rate: '0', subtotal: '500.00', discount_total: '0.00', tax_total: '0.00', total: '500.00', amount_paid: '0.00', balance_due: '500.00',
    sent_at: '2026-12-01T00:00:00Z', paid_at: null, has_simulated_payments: false, created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z', notes: '', terms: '', items: [], payments: [],
  }

  it('starts Stripe Checkout in stripe mode and never offers a test payment', async () => {
    ws.perms = ['invoices.view']
    routes['GET /invoices/summary/'] = () => [{ by_currency: {}, overdue_count: 0, payments_mode: 'stripe' }]
    routes['GET /invoices/i1/'] = () => [invoice]
    routes['POST /payments/invoices/i1/checkout/'] = () => [{ checkout_url: 'https://checkout.stripe.com/c/pay/cs_test_1', session_id: 'cs_test_1' }]
    renderRoute(<InvoiceDetailPage />, { path: '/app/invoices/:invoiceId', initial: '/app/invoices/i1' })
    await userEvent.click(await screen.findByRole('button', { name: /Pay by card/ }))
    await waitFor(() => expect(redirect.to).toHaveBeenCalledWith('https://checkout.stripe.com/c/pay/cs_test_1'))
    expect(screen.queryByRole('button', { name: /test mode/ })).not.toBeInTheDocument()
  })

  it('does not claim the payment is done when Stripe sends the client back', async () => {
    ws.perms = ['invoices.view']
    routes['GET /invoices/summary/'] = () => [{ by_currency: {}, overdue_count: 0, payments_mode: 'stripe' }]
    routes['GET /invoices/i1/'] = () => [invoice]
    renderRoute(<InvoiceDetailPage />, { path: '/app/invoices/:invoiceId', initial: '/app/invoices/i1?checkout=done' })
    expect(await screen.findByText(/It shows here once Stripe confirms it/)).toBeInTheDocument()
  })
})
