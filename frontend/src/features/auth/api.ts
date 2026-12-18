import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, refreshAccessToken } from '@/services/api'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import type { Session, User } from '@/types/api'

export async function bootstrapSession() {
  const store = useAuthStore.getState()
  const access = await refreshAccessToken()
  if (!access) {
    store.clear()
    return
  }
  try {
    const user = await api<User>('/auth/me/', { workspace: false })
    store.setSession(access, user)
  } catch {
    store.clear()
  }
}

export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession)
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<Session>('/auth/login/', { method: 'POST', body, workspace: false, noRetry: true }),
    onSuccess: (s) => setSession(s.access, s.user),
  })
}

export function useRegister() {
  const setSession = useAuthStore((s) => s.setSession)
  return useMutation({
    mutationFn: (body: { full_name: string; email: string; password: string }) =>
      api<Session>('/auth/register/', { method: 'POST', body, workspace: false, noRetry: true }),
    onSuccess: (s) => setSession(s.access, s.user),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/logout/', { method: 'POST', workspace: false, noRetry: true }),
    onSettled: () => {
      useAuthStore.getState().clear()
      useWorkspaceStore.getState().setActiveOrg(null)
      qc.clear()
    },
  })
}

export function useUpdateProfile() {
  const setUser = useAuthStore((s) => s.setUser)
  return useMutation({
    mutationFn: (body: Partial<Pick<User, 'full_name' | 'job_title' | 'timezone' | 'avatar_url'>> & { last_active_organization?: string | null }) =>
      api<User>('/auth/me/', { method: 'PATCH', body, workspace: false }),
    onSuccess: setUser,
  })
}

export function useChangePassword() {
  const setSession = useAuthStore((s) => s.setSession)
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api<Session>('/auth/password/change/', { method: 'POST', body, workspace: false }),
    onSuccess: (s) => setSession(s.access, s.user),
  })
}

export const authApi = {
  forgot: (email: string) =>
    api<{ detail: string }>('/auth/password/forgot/', { method: 'POST', body: { email }, workspace: false, noRetry: true }),
  reset: (body: { uid: string; token: string; new_password: string }) =>
    api<{ detail: string }>('/auth/password/reset/', { method: 'POST', body, workspace: false, noRetry: true }),
  verify: (token: string) =>
    api<{ detail: string; email: string }>('/auth/verify-email/', { method: 'POST', body: { token }, workspace: false, noRetry: true }),
  resendVerification: () => api<{ detail: string }>('/auth/verify-email/resend/', { method: 'POST', workspace: false }),
  onboarding: (body: {
    account_type: string
    work_type?: string
    team_size?: string
    goals?: string[]
    organization_name?: string
  }) => api<{ user: User; organization_id: string | null }>('/auth/onboarding/', { method: 'POST', body, workspace: false }),
}
