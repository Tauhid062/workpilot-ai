import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { AuditLog, Invitation, InvitationPreview, Member, Paginated, Role, RoleKey, Workspace } from '@/types/api'
import { workspaceKeys } from '@/features/workspace/api'

export function useMembers(orgId: string | undefined, params: { search?: string; role?: string; ordering?: string; page?: number }) {
  return useQuery({
    queryKey: ['members', orgId, params],
    queryFn: () => api<Paginated<Member>>(`/organizations/${orgId}/members/${qs(params)}`),
    enabled: !!orgId,
    placeholderData: keepPreviousData,
  })
}

export function useChangeRole(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ memberId, role }: { memberId: string; role: RoleKey }) =>
      api<Member>(`/organizations/${orgId}/members/${memberId}/`, { method: 'PATCH', body: { role } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['members', orgId] }),
  })
}

export function useRemoveMember(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (memberId: string) => api<void>(`/organizations/${orgId}/members/${memberId}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['members', orgId] })
      qc.invalidateQueries({ queryKey: workspaceKeys.all })
    },
  })
}

export function useInvitations(orgId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['invitations', orgId],
    queryFn: () => api<Paginated<Invitation>>(`/organizations/${orgId}/invitations/${qs({ status: 'pending', page_size: 100 })}`),
    enabled: !!orgId && enabled,
  })
}

export function useInvite(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; role: RoleKey; message?: string }) =>
      api<Invitation>(`/organizations/${orgId}/invitations/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invitations', orgId] }),
  })
}

export function useInvitationAction(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'revoke' | 'resend' }) =>
      api(`/organizations/${orgId}/invitations/${id}/${action}/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invitations', orgId] }),
  })
}

export function useRoles() {
  return useQuery({ queryKey: ['roles'], queryFn: () => api<Role[]>('/rbac/roles/', { workspace: false }), staleTime: Infinity })
}

export function useAuditLogs(orgId: string | undefined, params: { search?: string; page?: number }) {
  return useQuery({
    queryKey: ['audit', orgId, params],
    queryFn: () => api<Paginated<AuditLog>>(`/organizations/${orgId}/audit-logs/${qs(params)}`),
    enabled: !!orgId,
    placeholderData: keepPreviousData,
  })
}

export function useMyInvitations(enabled: boolean) {
  return useQuery({
    queryKey: ['my-invitations'],
    queryFn: () => api<Invitation[]>('/invitations/mine/', { workspace: false }),
    enabled,
  })
}

export function useAcceptMyInvitation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<Workspace>(`/invitations/mine/${id}/accept/`, { method: 'POST', workspace: false }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workspaceKeys.all })
      qc.invalidateQueries({ queryKey: ['my-invitations'] })
    },
  })
}

export const invitationApi = {
  preview: (token: string) => api<InvitationPreview>(`/invitations/${token}/`, { workspace: false, noRetry: true }),
  accept: (token: string) => api<Workspace>(`/invitations/${token}/`, { method: 'POST', workspace: false }),
}
