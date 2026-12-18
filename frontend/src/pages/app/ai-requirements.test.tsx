import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import type { Requirement } from '@/types/ai'
import { RequirementsPage } from './ai-requirements'

const ws = vi.hoisted(() => ({ isClient: false, perms: ['ai.requirements', 'projects.create'] as string[] }))
vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: ws.isClient, permissions: ws.perms, can: (p: string) => ws.perms.includes(p), workspace: {} }),
}))

const req: Requirement = {
  id: 'r1', title: 'Clinic booking app', status: 'draft', client: null, client_request: null, converted_project: null, created_by: null,
  provider: 'demo', model_name: 'demo', is_demo: true, created_at: '', updated_at: '', input_text: 'Patients book appointments online.',
  decisions: {},
  analysis: {
    overview: { summary: 'Online booking for a clinic.', project_type: 'Web app', target_users: ['Patients'] },
    functional_requirements: [{ id: 'f1', title: 'Book a slot', description: 'Pick a time', priority: 'must' }],
    non_functional_requirements: [], tech_stack: [], modules: [], phases: [],
    tasks: [{ id: 't1', title: 'Build calendar', module: 'Booking', phase: 'Build', estimate_hours: 16, priority: 'high' }, { id: 't2', title: 'SMS reminders', module: 'Alerts', phase: 'Build', estimate_hours: 8, priority: 'medium' }],
    milestones: [{ id: 'm1', title: 'Beta', description: '', phase: 'Build' }],
    risks: [], missing_requirements: ['Payment provider'], client_questions: [],
  },
}

let calls: { method: string; path: string; body: unknown }[]
let current: Requirement
beforeEach(() => {
  calls = []
  current = structuredClone(req)
  ws.isClient = false
  ws.perms = ['ai.requirements', 'projects.create']
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://x').pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    if (path === '/ai/status/') return jsonResponse({ provider: 'demo', model: '', demo: true, configured: false, monthly_token_limit: 0, month_tokens: 0 })
    if (path === '/ai/requirements/r1/') return jsonResponse(current)
    if (path === '/ai/requirements/r1/decisions/') {
      current = { ...current, decisions: { tasks: { [body.item_id]: body.decision } } }
      return jsonResponse(current)
    }
    if (path === '/ai/requirements/r1/convert/') return jsonResponse({ project_id: 'p1', key: 'CBA', name: 'Clinic booking app', tasks: 1, milestones: 1 }, 201)
    if (path.startsWith('/clients/')) return jsonResponse({ count: 0, next: null, previous: null, results: [] })
    return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

const page = () => renderRoute(<RequirementsPage />, { path: '/app/ai/requirements/:requirementId', initial: '/app/ai/requirements/r1' })

describe('requirement analyzer', () => {
  it('rejects an item and leaves it out of the project, created only on confirm', async () => {
    const { router } = page()
    expect(await screen.findByText('Build calendar')).toBeInTheDocument()
    const row = screen.getByText('SMS reminders').closest('li')!
    await userEvent.click(within(row).getByRole('button', { name: 'Reject' }))
    await waitFor(() => expect(calls.some((c) => c.path.endsWith('/decisions/'))).toBe(true))
    expect(calls.find((c) => c.path.endsWith('/decisions/'))!.body).toEqual({ section: 'tasks', item_id: 't2', decision: 'rejected' })

    await userEvent.click(screen.getByRole('button', { name: /Turn into a project/ }))
    expect(await screen.findByText(/Add 1 tasks/)).toBeInTheDocument()
    expect(calls.some((c) => c.path.endsWith('/convert/'))).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Create project' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/app/projects/p1'))
    expect(calls.find((c) => c.path.endsWith('/convert/'))!.body).toMatchObject({ confirm: true, name: 'Clinic booking app', include_tasks: true })
  })

  it('lets a client share but not create a project', async () => {
    ws.isClient = true
    ws.perms = ['ai.requirements']
    page()
    expect(await screen.findByRole('button', { name: /Share with the team/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Turn into a project/ })).toBeNull()
    expect(screen.getAllByText('Demo mode').length).toBeGreaterThan(0)
  })
})
