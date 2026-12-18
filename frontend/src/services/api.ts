/**
 * Thin fetch wrapper for the WorkPilot API.
 *
 * - Access token lives in memory (auth store). The refresh token is an
 *   httpOnly cookie the browser sends to /api/v1/auth/ only.
 * - On a 401 we refresh once (single flight) and retry the request.
 * - Every failure becomes an ApiError with the backend's code and message,
 *   so the UI never shows a fake success or swallows an error.
 */
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'

export const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '') + '/api/v1'

export class ApiError extends Error {
  status: number
  code: string
  details?: Record<string, unknown>

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }

  /** Field-level messages from a validation error, keyed by field name. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    if (!this.details) return out
    for (const [key, value] of Object.entries(this.details)) {
      out[key] = Array.isArray(value) ? String(value[0]) : String(value)
    }
    return out
  }
}

interface RequestOptions {
  method?: string
  body?: unknown
  /** Send the active workspace header. Defaults to true. */
  workspace?: boolean
  /** Skip the refresh-and-retry dance (used by auth endpoints). */
  noRetry?: boolean
  signal?: AbortSignal
}

let refreshing: Promise<string | null> | null = null

export async function refreshAccessToken(): Promise<string | null> {
  if (!refreshing) {
    refreshing = fetch(`${API_BASE}/auth/refresh/`, { method: 'POST', credentials: 'include' })
      .then(async (res) => {
        if (!res.ok) return null
        const data = (await res.json()) as { access: string }
        useAuthStore.getState().setAccess(data.access)
        return data.access
      })
      .catch(() => null)
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

async function toError(res: Response): Promise<ApiError> {
  let payload: { error?: { code?: string; message?: string; details?: Record<string, unknown> } } = {}
  try {
    payload = await res.json()
  } catch {
    /* non-JSON error page */
  }
  const err = payload.error ?? {}
  const fallback =
    res.status >= 500 ? 'Something went wrong on our side. Please try again.' : `Request failed (${res.status}).`
  return new ApiError(res.status, err.code ?? 'error', err.message ?? fallback, err.details)
}

export async function api<T = unknown>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, workspace = true, noRetry = false, signal } = opts
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const access = useAuthStore.getState().access
  if (access) headers.Authorization = `Bearer ${access}`
  const orgId = useWorkspaceStore.getState().activeOrgId
  if (workspace && orgId) headers['X-Organization-ID'] = orgId

  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'include',
      signal,
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network_error', "Can't reach the server. Check your connection and try again.")
  }

  if (res.status === 401 && !noRetry && access) {
    const fresh = await refreshAccessToken()
    if (fresh) return api<T>(path, { ...opts, noRetry: true })
    useAuthStore.getState().clear()
  }
  if (!res.ok) throw await toError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export function qs(params: Record<string, string | number | boolean | undefined | null>) {
  const search = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') search.set(k, String(v))
  }
  const s = search.toString()
  return s ? `?${s}` : ''
}
