import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import type { CommunicationDraft } from '@/types/ai'
import { CommunicationPage } from './ai-communication'

vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: false, permissions: ['ai.use'], can: () => false, workspace: {} }),
}))

const base: CommunicationDraft = {
  id: 'd1', kind: 'client_update', tone: 'friendly', subject: 'Atlas update', body: 'Hi Sam, we are on track.', key_points: ['8 of 12 tasks done'],
  status: 'draft', inputs: {}, project: null, client: null, approved_by: null, approved_at: null,
  provider: 'demo', model_name: 'demo', is_demo: true, created_at: '', updated_at: '1',
}

let draft: CommunicationDraft
let calls: { method: string; path: string; body: unknown }[]
beforeEach(() => {
  draft = { ...base }
  calls = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://x').pathname.replace('/api/v1/organizations/org1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ method, path, body })
    if (path === '/ai/status/') return jsonResponse({ provider: 'demo', model: '', demo: true, configured: false, monthly_token_limit: 0, month_tokens: 0 })
    if (path === '/ai/communication/generate/') return jsonResponse(draft, 201)
    if (path === '/ai/communication/' ) return jsonResponse({ count: calls.some((c) => c.path.endsWith('/generate/')) ? 1 : 0, next: null, previous: null, results: calls.some((c) => c.path.endsWith('/generate/')) ? [draft] : [] })
    if (path === '/ai/communication/d1/' && method === 'PATCH') {
      draft = { ...draft, ...body, status: 'draft', updated_at: '2' }
      return jsonResponse(draft)
    }
    if (path === '/ai/communication/d1/approve/') {
      draft = { ...draft, status: 'approved', updated_at: '3' }
      return jsonResponse(draft)
    }
    if (path.startsWith('/projects/')) return jsonResponse({ count: 0, next: null, previous: null, results: [] })
    return jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('communication drafts', () => {
  it('needs an approval, after edits too, before the draft can be copied', async () => {
    renderRoute(<CommunicationPage />)
    await userEvent.click(await screen.findByRole('button', { name: /Write draft/ }))
    const body = await screen.findByLabelText('Message')
    expect(body).toHaveValue('Hi Sam, we are on track.')
    expect(screen.queryByRole('button', { name: /Copy/ })).toBeNull()

    await userEvent.type(body, ' See you Friday.')
    await userEvent.click(screen.getByRole('button', { name: /Approve/ }))
    await waitFor(() => expect(calls.some((c) => c.path.endsWith('/approve/'))).toBe(true))
    const patch = calls.find((c) => c.method === 'PATCH')!
    expect(patch.body).toEqual({ subject: 'Atlas update', body: 'Hi Sam, we are on track. See you Friday.' })
    expect(await screen.findByRole('button', { name: /Copy/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open in email app/ }).getAttribute('href')).toContain('mailto:?subject=Atlas%20update')
  })
})
