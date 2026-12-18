import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import { jsonResponse } from '@/test/utils'
import { api, ApiError, qs } from './api'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ access: 'old-token', user: null, status: 'authenticated' })
  useWorkspaceStore.setState({ activeOrgId: 'org-1' })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('api client', () => {
  it('sends the token and the workspace header', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }))
    await api('/things/')
    const [, init] = fetchMock.mock.calls[0]
    const headers = init!.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer old-token')
    expect(headers['X-Organization-ID']).toBe('org-1')
  })

  it('leaves the workspace header off when asked', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}))
    await api('/auth/me/', { workspace: false })
    expect((fetchMock.mock.calls[0][1]!.headers as Record<string, string>)['X-Organization-ID']).toBeUndefined()
  })

  it('turns the error shape into an ApiError with field errors', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error: { code: 'validation_error', message: 'Check the form.', details: { email: ['Already used.'] } } }, 400),
    )
    const err = (await api('/x/').catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('validation_error')
    expect(err.fieldErrors()).toEqual({ email: 'Already used.' })
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'not_authenticated', message: 'Expired' } }, 401))
      .mockResolvedValueOnce(jsonResponse({ access: 'new-token' }))
      .mockResolvedValueOnce(jsonResponse({ hello: 'world' }))
    await expect(api('/x/')).resolves.toEqual({ hello: 'world' })
    expect(fetchMock.mock.calls[1][0]).toContain('/auth/refresh/')
    expect((fetchMock.mock.calls[2][1]!.headers as Record<string, string>).Authorization).toBe('Bearer new-token')
  })

  it('signs out locally when the refresh fails', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'not_authenticated', message: 'Expired' } }, 401))
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'token_not_valid', message: 'Bad' } }, 401))
    await expect(api('/x/')).rejects.toBeInstanceOf(ApiError)
    expect(useAuthStore.getState().status).toBe('anonymous')
  })

  it('reports a network failure plainly, not as success', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await expect(api('/x/')).rejects.toMatchObject({ code: 'network_error' })
  })

  it('builds query strings without empty values', () => {
    expect(qs({ a: 1, b: '', c: undefined, d: 'x y' })).toBe('?a=1&d=x+y')
    expect(qs({})).toBe('')
  })
})
