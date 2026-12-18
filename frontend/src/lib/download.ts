import { API_BASE, ApiError, refreshAccessToken } from '@/services/api'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'

/**
 * Download a file (PDF, CSV) from the API. The access token stays in memory,
 * so a plain link can't carry it: we fetch the file and hand the browser a blob.
 * Errors come back as ApiError with the server's message.
 */
export async function downloadFile(path: string, filename: string, retried = false): Promise<void> {
  const headers: Record<string, string> = {}
  const access = useAuthStore.getState().access
  if (access) headers.Authorization = `Bearer ${access}`
  const orgId = useWorkspaceStore.getState().activeOrgId
  if (orgId) headers['X-Organization-ID'] = orgId

  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { headers, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'network_error', "Can't reach the server. Check your connection and try again.")
  }
  if (res.status === 401 && !retried && access && (await refreshAccessToken())) return downloadFile(path, filename, true)
  if (!res.ok) {
    let err: { code?: string; message?: string } = {}
    try {
      err = ((await res.json()) as { error?: typeof err }).error ?? {}
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, err.code ?? 'error', err.message ?? `Download failed (${res.status}).`)
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
