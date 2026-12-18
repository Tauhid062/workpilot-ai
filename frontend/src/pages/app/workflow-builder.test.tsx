import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import type { NodeDef, WorkflowDetail } from '@/types/workflows'
import { WorkflowBuilderPage } from './workflow-builder'

vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: false, permissions: ['workflows.manage'], can: () => true, workspace: {} }),
}))

const node = (over: Partial<NodeDef>): NodeDef => ({
  type: 'x', kind: 'action', label: 'X', description: '', icon: 'bell', fields: [], outputs: ['next'], available: true,
  available_note: '', always_needs_approval: false, needs_approval_when: null, objects: [], field_paths: [], ...over,
})
const registry = {
  nodes: [
    node({ type: 'trigger.task_created', kind: 'trigger', label: 'Task created', field_paths: ['task.title'] }),
    node({ type: 'action.notify', label: 'Send a notification', fields: [{ name: 'title', label: 'Title', type: 'text', required: true, templated: true }] }),
    node({ type: 'action.slack', label: 'Post to Slack', available: false, available_note: 'Connect Slack first.' }),
  ],
  run_variables: { now: 'Now' },
  limits: { nodes: 40, edges: 80 },
}
const workflow: WorkflowDetail = {
  id: 'w1', name: 'Alerts', description: '', trigger_type: '', trigger_label: '', is_active: false, version: 1, run_as: null,
  activated_at: null, last_run_at: null, created_at: '', updated_at: '', runs_7d: 0, failed_7d: 0, waiting: 0,
  graph: { nodes: [], edges: [] }, max_attempts: 3, retry_delay_seconds: 60, issues: [],
}

let calls: { method: string; path: string; body: unknown }[]
beforeEach(() => {
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://x').pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    if (path === '/workflows/registry/') return jsonResponse(registry)
    if (path === '/workflows/w1/' && method === 'GET') return jsonResponse(workflow)
    if (path === '/workflows/w1/' && method === 'PATCH') return jsonResponse({ ...workflow, ...body, version: 2 })
    if (path === '/workflows/validate/') return jsonResponse({ valid: true, issues: [] })
    if (path.startsWith('/workflow-runs/') || path.startsWith('/workflows/w1/executions/')) return jsonResponse({ count: 0, next: null, previous: null, results: [] })
    return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('workflow builder', () => {
  it('adds steps from the palette, keeps one trigger, and saves them as a graph', async () => {
    renderRoute(<WorkflowBuilderPage />, { path: '/app/workflows/:workflowId', initial: '/app/workflows/w1' })
    expect(await screen.findByRole('button', { name: 'Add Post to Slack' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Add Task created' }))
    await userEvent.click(screen.getByRole('button', { name: 'Add Task created' }))
    await userEvent.click(screen.getByRole('button', { name: 'Add Send a notification' }))
    await userEvent.click(screen.getByRole('button', { name: /Save/ }))
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true))
    const { graph } = calls.find((c) => c.method === 'PATCH')!.body as { graph: WorkflowDetail['graph'] }
    expect(graph.nodes.map((n) => [n.id, n.type])).toEqual([['trigger', 'trigger.task_created'], ['notify-1', 'action.notify']])
    expect(graph.edges).toEqual([])
  })
})
