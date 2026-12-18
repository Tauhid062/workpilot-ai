import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import { workspaceKeys } from '@/features/workspace/api'
import type { AnalyticsOverview, BillingRecord, BillingSummary, PlanCode } from '@/types/finance'

const base = (orgId: string) => `/organizations/${orgId}`

export function useAnalytics(orgId: string, range: { from?: string; to?: string }) {
  return useQuery({
    queryKey: ['analytics', orgId, range],
    queryFn: () => api<AnalyticsOverview>(`${base(orgId)}/analytics/overview/${qs(range)}`),
    placeholderData: keepPreviousData,
  })
}

export function useBilling(orgId: string) {
  return useQuery({ queryKey: ['billing', orgId], queryFn: () => api<BillingSummary>(`${base(orgId)}/billing/`) })
}

export function useBillingHistory(orgId: string) {
  return useQuery({ queryKey: ['billing', orgId, 'history'], queryFn: () => api<BillingRecord[]>(`${base(orgId)}/billing/history/`) })
}

export function useChangePlan(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (plan: PlanCode) => api<BillingSummary>(`${base(orgId)}/billing/change-plan/`, { method: 'POST', body: { plan } }),
    onSuccess: (data) => {
      qc.setQueryData(['billing', orgId], data)
      qc.invalidateQueries({ queryKey: ['billing', orgId, 'history'] })
      qc.invalidateQueries({ queryKey: workspaceKeys.all })
    },
  })
}
