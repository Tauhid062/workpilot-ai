import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { AuditLog, Paginated } from '@/types/api'

export interface AdminOverview {
  users: { total: number; active: number; verified: number; new_30d: number }
  organizations: { total: number; companies: number; freelancers: number; active_7d: number }
  signups_30d: { date: string; count: number }[]
  memberships_by_role: { role: string; name: string; count: number }[]
  organizations_by_plan: { plan: string; count: number }[]
  projects_total: number | null
  ai_usage: { since: string; calls: number; failed: number; demo: number; input_tokens: number; output_tokens: number } | null
  revenue: unknown | null
  simulated_plan_charges?: { count: number; list_price_total_usd: string }
}

export interface AdminUser {
  id: string
  email: string
  full_name: string
  account_type: string
  is_active: boolean
  is_superuser: boolean
  email_verified_at: string | null
  last_login: string | null
  date_joined: string
  workspace_count: number
}

export interface AdminOrg {
  id: string
  name: string
  slug: string
  kind: string
  plan: string
  member_count: number
  owner_email: string | null
  created_at: string
  deleted_at: string | null
}

export const useAdminOverview = () =>
  useQuery({ queryKey: ['admin', 'overview'], queryFn: () => api<AdminOverview>('/admin/overview/', { workspace: false }) })

export const useAdminUsers = (params: { search?: string; page?: number; ordering?: string }) =>
  useQuery({
    queryKey: ['admin', 'users', params],
    queryFn: () => api<Paginated<AdminUser>>(`/admin/users/${qs(params)}`, { workspace: false }),
    placeholderData: keepPreviousData,
  })

export const useAdminOrgs = (params: { search?: string; page?: number; ordering?: string }) =>
  useQuery({
    queryKey: ['admin', 'orgs', params],
    queryFn: () => api<Paginated<AdminOrg>>(`/admin/organizations/${qs(params)}`, { workspace: false }),
    placeholderData: keepPreviousData,
  })

export const useAdminAudit = (params: { search?: string; page?: number }) =>
  useQuery({
    queryKey: ['admin', 'audit', params],
    queryFn: () => api<Paginated<AuditLog>>(`/admin/audit-logs/${qs(params)}`, { workspace: false }),
    placeholderData: keepPreviousData,
  })

export function useSetUserActive() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      api<AdminUser>(`/admin/users/${id}/${active ? 'activate' : 'deactivate'}/`, { method: 'POST', workspace: false }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin'] }),
  })
}
