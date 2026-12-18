import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderRoute } from '@/test/utils'
import type { AIMessage } from '@/types/ai'
import { AssistantPage } from './ai-assistant'

vi.mock('@/features/workspace/api', () => ({
  useWorkspaceInfo: () => ({ orgId: 'org1', isClient: false, permissions: ['ai.use'], can: () => true, workspace: {} }),
}))

const status = { provider: 'demo', model: '', demo: true, configured: false, monthly_token_limit: 0, month_tokens: 0 }
const meta = { provider: 'demo', model_name: 'demo', is_demo: true }

function answer(over: Partial<AIMessage> = {}): AIMessage {
  return {
    id: 'm2', role: 'assistant', content: '**1 project** is overdue.', tool_calls: [], sources: [{ type: 'project', id: 'p1', label: 'ATL · Atlas' }],
    pending_action: null, created_at: '', ...meta, ...over,
  }
}

let routes: Record<string, (init?: RequestInit) => Response>
beforeEach(() => {
  routes = {}
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://x').pathname.replace('/api/v1/organizations/org1/ai', '')
    if (path === '/status/') return jsonResponse(status)
    if (path === '/assistant/conversations/') return jsonResponse({ count: 0, next: null, previous: null, results: [] })
    const handler = routes[`${init?.method ?? 'GET'} ${path}`]
    return handler ? handler(init) : jsonResponse({ error: { code: 'not_found', message: 'Not found.' } }, 404)
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('AI assistant', () => {
  it('answers a suggested prompt with sources and labels demo answers', async () => {
    const chat = vi.fn(() => jsonResponse({ conversation: { id: 'c1', title: 'Overdue', created_at: '', updated_at: '' }, message: answer() }))
    routes['POST /assistant/chat/'] = chat
    routes['GET /assistant/conversations/c1/'] = () =>
      jsonResponse({ id: 'c1', title: 'Overdue', created_at: '', updated_at: '', messages: [{ ...answer(), id: 'm1', role: 'user', content: 'Which projects are overdue?', sources: [] }, answer()] })
    renderRoute(<AssistantPage />)
    expect(await screen.findByText(/No Anthropic API key is set/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Which projects are overdue?' }))
    expect(await screen.findByText('1 project')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'ATL · Atlas' })).toHaveAttribute('href', '/app/projects/p1')
    expect(screen.getAllByText('Demo mode').length).toBeGreaterThan(0)
    expect(JSON.parse(String((chat.mock.calls[0] as unknown as [RequestInit])[0].body))).toEqual({ conversation_id: null, message: 'Which projects are overdue?' })
  })

  it('shows a failure honestly and gives the question back', async () => {
    routes['POST /assistant/chat/'] = () => jsonResponse({ error: { code: 'ai_unavailable', message: 'The AI service is busy.' } }, 503)
    renderRoute(<AssistantPage />)
    const box = await screen.findByRole('textbox', { name: 'Ask the assistant' })
    await userEvent.type(box, 'Who is overloaded?{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('The AI service is busy.')
    expect(box).toHaveValue('Who is overloaded?')
    expect(screen.queryByText(/overloaded/, { selector: 'p.rounded-2xl' })).toBeNull()
  })

  it('changes nothing until a proposed action is confirmed', async () => {
    const pending = answer({ content: 'I can add that task.', sources: [], pending_action: { type: 'create_task', summary: "Create 'Fix login' in ATL", params: {}, status: 'pending', result: null } })
    let current = pending
    routes['GET /assistant/conversations/c1/'] = () => jsonResponse({ id: 'c1', title: 'Task', created_at: '', updated_at: '', messages: [current] })
    const confirm = vi.fn(() => {
      current = { ...pending, pending_action: { ...pending.pending_action!, status: 'confirmed', result: { task_id: 't9', code: 'ATL-9' } } }
      return jsonResponse(current)
    })
    routes['POST /assistant/actions/m2/confirm/'] = confirm
    renderRoute(<AssistantPage />, { initial: '/?c=c1' })
    expect(await screen.findByText('Waiting for your confirmation')).toBeInTheDocument()
    expect(confirm).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    await waitFor(() => expect(confirm).toHaveBeenCalledOnce())
    expect(await screen.findByRole('link', { name: 'Open ATL-9' })).toHaveAttribute('href', '/app/tasks?task=t9')
  })
})
