import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type { Bug, BugDetail, BugInput, BugStatus } from '@/types/finance'

const base = (orgId: string) => `/organizations/${orgId}/bugs`
type Params = Record<string, string | number | undefined>

export function useBugs(orgId: string, params: Params = {}) {
  return useQuery({
    queryKey: ['bugs', orgId, params],
    queryFn: () => api<Paginated<Bug>>(`${base(orgId)}/${qs(params)}`),
    placeholderData: keepPreviousData,
  })
}

export function useBug(orgId: string, id: string | null) {
  return useQuery({
    queryKey: ['bugs', orgId, 'detail', id],
    queryFn: () => api<BugDetail>(`${base(orgId)}/${id}/`),
    enabled: !!id,
  })
}

export function useSaveBug(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<BugInput> }) =>
      id ? api<BugDetail>(`${base(orgId)}/${id}/`, { method: 'PATCH', body }) : api<BugDetail>(`${base(orgId)}/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['bugs', orgId] }),
  })
}

export function useBugStatus(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status, resolution }: { id: string; status: BugStatus; resolution?: string }) =>
      api<BugDetail>(`${base(orgId)}/${id}/status/`, { method: 'POST', body: { status, resolution } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['bugs', orgId] }),
  })
}

export interface BugSuggestion {
  title: string
  description: string
  steps_to_reproduce: string[]
  expected_result: string
  actual_result: string
  severity: string
  severity_reason: string
  missing_information: string[]
  test_cases: { title: string; steps: string[]; expected: string }[]
}
export interface SimilarBug { id: string; code: string; title: string; status: BugStatus; score: number }
interface AiMeta { provider: string; model_name: string; is_demo: boolean }
export interface BugAssistResult extends AiMeta { suggestion: BugSuggestion; similar: SimilarBug[] }
export interface QASummary extends AiMeta {
  facts: Record<string, unknown>
  headline: string
  summary: string
  risks: string[]
  next_steps: string[]
}

/** AI help for a bug report: a cleaner write-up, a severity with its reason, and bugs that look the same. */
export function useBugAssist(orgId: string) {
  return useMutation({
    mutationFn: (body: Partial<BugInput>) => api<BugAssistResult>(`${base(orgId)}/assist/`, { method: 'POST', body }),
  })
}

export function useQASummary(orgId: string) {
  return useMutation({
    mutationFn: (project: string) => api<QASummary>(`${base(orgId)}/qa-summary/`, { method: 'POST', body: { project } }),
  })
}
