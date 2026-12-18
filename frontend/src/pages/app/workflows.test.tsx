import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import { WorkflowsPage } from './workflows'

vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: false, permissions: ['workflows.manage', 'workflows.approve'], can: () => true, workspace: {} }),
}))

let calls: { method: string; path: string; body: unknown }[]
beforeEach(() => {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://x').pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    if (path === '/workflows/' && method === 'GET') return jsonResponse([])
    if (path === '/workflows/' && method === 'POST') return jsonResponse({ id: 'w2', name: body.name }, 201)
    if (path === '/workflows/templates/') return jsonResponse([{ key: 'urgent_task_alert', name: 'Urgent task alert', description: 'Tell the lead.', needs_project: false, trigger_type: 'trigger.task_created' }])
    if (path === '/workflows/from-template/') return jsonResponse({ id: 'w1', name: 'Urgent task alert' }, 201)
    if (path === '/workflow-approvals/') return jsonResponse([])
    return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('workflows list', () => {
  it('opens the builder for a workflow made from a template', async () => {
    const { router } = renderRoute(<WorkflowsPage />, { path: '/app/workflows', initial: '/app/workflows' })
    await userEvent.click(await screen.findByRole('button', { name: 'Use template Urgent task alert' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/app/workflows/w1'))
    expect(calls.find((c) => c.path === '/workflows/from-template/')!.body).toEqual({ key: 'urgent_task_alert' })
  })

  it('creates an empty workflow with the name given', async () => {
    const { router } = renderRoute(<WorkflowsPage />, { path: '/app/workflows', initial: '/app/workflows' })
    await userEvent.click(await screen.findByRole('button', { name: /New workflow/ }))
    await userEvent.type(await screen.findByLabelText(/Name/), 'Weekly digest')
    await userEvent.click(screen.getByRole('button', { name: 'Create and open' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/app/workflows/w2'))
    expect(calls.find((c) => c.path === '/workflows/' && c.method === 'POST')!.body).toEqual({ name: 'Weekly digest', graph: { nodes: [], edges: [] } })
  })
})
