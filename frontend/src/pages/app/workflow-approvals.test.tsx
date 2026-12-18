import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import type { Approval } from '@/types/workflows'
import { WorkflowApprovalsPage } from './workflow-approvals'

const ws = vi.hoisted(() => ({ isClient: false }))
vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: ws.isClient, permissions: ['workflows.approve'], can: () => !ws.isClient, workspace: {} }),
}))

const pending: Approval = {
  id: 'a1', node_id: 'approval-1', title: 'Send the weekly update to the client?', status: 'pending', expires_at: null,
  decided_by: null, decided_at: null, note: '', execution: 'r1', message: 'Check the draft first.', approver: 'approvers',
  approver_label: 'Anyone who can approve', workflow: { id: 'w1', name: 'Weekly client update' }, project: { id: 'p1', name: 'Atlas' },
  created_at: '2026-12-17T08:00:00Z', can_decide: true,
}

let calls: { method: string; path: string; body: unknown }[]
let decided = false
beforeEach(() => {
  calls = []
  decided = false
  ws.isClient = false
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url, 'http://x')
    const path = u.pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    if (path === '/workflow-approvals/') {
      const waiting = u.searchParams.get('status') === 'pending'
      const rows = waiting ? (decided ? [] : [pending]) : decided ? [{ ...pending, status: 'approved', can_decide: false }] : []
      return jsonResponse(rows)
    }
    if (path === '/workflow-approvals/a1/approve/') {
      decided = true
      return jsonResponse({ ...pending, status: 'approved', can_decide: false })
    }
    return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('workflow approvals', () => {
  it('approves with the note written', async () => {
    renderRoute(<WorkflowApprovalsPage />)
    expect(await screen.findByText('Send the weekly update to the client?')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText(/Note/), 'Looks good')
    await userEvent.click(screen.getByRole('button', { name: /Approve/ }))
    await waitFor(() => expect(calls.some((c) => c.path === '/workflow-approvals/a1/approve/')).toBe(true))
    expect(calls.find((c) => c.path === '/workflow-approvals/a1/approve/')!.body).toEqual({ note: 'Looks good' })
    await waitFor(() => expect(screen.queryByText('Send the weekly update to the client?')).toBeNull())
  })

  it('shows clients nothing and asks the server for nothing', async () => {
    ws.isClient = true
    renderRoute(<WorkflowApprovalsPage />)
    await screen.findByText(/approv/i)
    expect(calls.filter((c) => c.path.startsWith('/workflow-approvals'))).toEqual([])
  })
})
