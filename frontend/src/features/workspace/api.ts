import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/services/api'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import type { Organization, Workspace } from '@/types/api'

export const workspaceKeys = {
  all: ['workspaces'] as const,
}

export function useWorkspaces() {
  const authed = useAuthStore((s) => s.status === 'authenticated')
  return useQuery({
    queryKey: workspaceKeys.all,
    queryFn: () => api<Workspace[]>('/organizations/', { workspace: false }),
    enabled: authed,
    staleTime: 60_000,
  })
}

/** The workspace the user is working in, with their role and permissions. */
export function useActiveWorkspace() {
  const { data, ...rest } = useWorkspaces()
  const activeOrgId = useWorkspaceStore((s) => s.activeOrgId)
  const workspace = data?.find((w) => w.organization.id === activeOrgId) ?? null
  return { workspace, workspaces: data ?? [], ...rest }
}

export function useCan(permission: string | string[]) {
  const { workspace } = useActiveWorkspace()
  const list = Array.isArray(permission) ? permission : [permission]
  return !!workspace && list.every((p) => workspace.permissions.includes(p))
}

export function useCreateWorkspace() {
  const qc = useQueryClient()
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  return useMutation({
    mutationFn: (body: { name: string; kind?: Organization['kind'] }) =>
      api<Workspace>('/organizations/', { method: 'POST', body, workspace: false }),
    onSuccess: async (w) => {
      await qc.invalidateQueries({ queryKey: workspaceKeys.all })
      setActive(w.organization.id)
    },
  })
}

export function useUpdateWorkspace(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Partial<Organization>) =>
      api<Organization>(`/organizations/${orgId}/`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: workspaceKeys.all }),
  })
}

export function useDeleteWorkspace(orgId: string) {
  const qc = useQueryClient()
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  return useMutation({
    mutationFn: () => api<void>(`/organizations/${orgId}/`, { method: 'DELETE' }),
    onSuccess: async () => {
      setActive(null)
      await qc.invalidateQueries({ queryKey: workspaceKeys.all })
    },
  })
}

export function useLeaveWorkspace(orgId: string) {
  const qc = useQueryClient()
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  return useMutation({
    mutationFn: () => api<void>(`/organizations/${orgId}/leave/`, { method: 'POST' }),
    onSuccess: async () => {
      setActive(null)
      await qc.invalidateQueries({ queryKey: workspaceKeys.all })
    },
  })
}

/** For pages inside RequireWorkspace: the workspace is always there. */
export function useWorkspaceInfo() {
  const { workspace } = useActiveWorkspace()
  const ws = workspace!
  const permissions = ws.permissions
  return {
    workspace: ws,
    orgId: ws.organization.id,
    permissions,
    isClient: ws.role === 'client',
    can: (p: string) => permissions.includes(p),
  }
}
