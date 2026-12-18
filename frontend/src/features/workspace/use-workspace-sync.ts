import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '@/services/api'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import { useWorkspaces } from './api'

/**
 * Keep the active workspace valid: the persisted choice if the user still belongs to it,
 * else their last active workspace, else the first one.
 */
export function useWorkspaceSync() {
  const { data } = useWorkspaces()
  const user = useAuthStore((s) => s.user)
  const activeOrgId = useWorkspaceStore((s) => s.activeOrgId)
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)

  useEffect(() => {
    if (!data) return
    const ids = data.map((w) => w.organization.id)
    if (activeOrgId && ids.includes(activeOrgId)) return
    const fallback = user?.last_active_organization && ids.includes(user.last_active_organization)
      ? user.last_active_organization
      : ids[0] ?? null
    if (fallback !== activeOrgId) setActive(fallback)
  }, [data, activeOrgId, user?.last_active_organization, setActive])
}

/** Switch workspace: drop cached data from the old one and remember the choice on the server. */
export function useSwitchWorkspace() {
  const qc = useQueryClient()
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  const setUser = useAuthStore((s) => s.setUser)
  return (orgId: string) => {
    if (useWorkspaceStore.getState().activeOrgId === orgId) return
    setActive(orgId)
    qc.removeQueries({ predicate: (q) => !['workspaces', 'roles', 'my-invitations', 'admin'].includes(String(q.queryKey[0])) })
    api('/auth/me/', { method: 'PATCH', body: { last_active_organization: orgId }, workspace: false })
      .then((u) => setUser(u as never))
      .catch(() => {
        /* remembering the choice is best effort; the local choice still applies */
      })
  }
}
