import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type {
  AIMessage,
  AIStatus,
  AIUsageSummary,
  ChatResult,
  CommunicationDraft,
  Conversation,
  ConversationDetail,
  DraftInput,
  ItemSectionKey,
  PlanInputs,
  ProjectPlan,
  Requirement,
  RequirementSummary,
  SectionKey,
} from '@/types/ai'

const base = (orgId: string) => `/organizations/${orgId}/ai`

export const aiKeys = {
  status: (orgId: string) => ['ai', orgId, 'status'] as const,
  usage: (orgId: string) => ['ai', orgId, 'usage'] as const,
  requirements: (orgId: string) => ['ai', orgId, 'requirements'] as const,
  plans: (orgId: string) => ['ai', orgId, 'plans'] as const,
  drafts: (orgId: string) => ['ai', orgId, 'drafts'] as const,
  conversations: (orgId: string) => ['ai', orgId, 'conversations'] as const,
}

export function useAIStatus(orgId: string) {
  return useQuery({ queryKey: aiKeys.status(orgId), queryFn: () => api<AIStatus>(`${base(orgId)}/status/`), staleTime: 60_000 })
}

export function useAIUsage(orgId: string, enabled = true) {
  return useQuery({ queryKey: aiKeys.usage(orgId), queryFn: () => api<AIUsageSummary>(`${base(orgId)}/usage/`), enabled })
}

/** Every AI call changes this month's usage, so refresh the counters after one. */
function useAfterAI(orgId: string) {
  const qc = useQueryClient()
  return (...keys: readonly unknown[][]) => {
    qc.invalidateQueries({ queryKey: aiKeys.status(orgId) })
    qc.invalidateQueries({ queryKey: aiKeys.usage(orgId) })
    for (const k of keys) qc.invalidateQueries({ queryKey: k })
  }
}

// --- requirements ------------------------------------------------------------
export function useRequirements(orgId: string) {
  return useQuery({
    queryKey: aiKeys.requirements(orgId),
    queryFn: () => api<Paginated<RequirementSummary>>(`${base(orgId)}/requirements/${qs({ page_size: 50 })}`),
  })
}

export function useRequirement(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: [...aiKeys.requirements(orgId), 'detail', id],
    queryFn: () => api<Requirement>(`${base(orgId)}/requirements/${id}/`),
    enabled: !!id,
  })
}

function useRequirementAction<TBody>(orgId: string, action: string, ai = false) {
  const qc = useQueryClient()
  const after = useAfterAI(orgId)
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TBody }) =>
      api<Requirement>(`${base(orgId)}/requirements/${id}/${action}/`, { method: 'POST', body }),
    onSuccess: (data) => {
      qc.setQueryData([...aiKeys.requirements(orgId), 'detail', data.id], data)
      qc.invalidateQueries({ queryKey: aiKeys.requirements(orgId), exact: false })
      if (ai) after()
    },
  })
}

export function useAnalyzeRequirements(orgId: string) {
  const after = useAfterAI(orgId)
  return useMutation({
    mutationFn: (body: { title?: string; text: string; client_id?: string | null }) =>
      api<Requirement>(`${base(orgId)}/requirements/analyze/`, { method: 'POST', body }),
    onSuccess: () => after([...aiKeys.requirements(orgId)]),
  })
}

export const useRegenerateSection = (orgId: string) =>
  useRequirementAction<{ section: SectionKey; instructions?: string }>(orgId, 'regenerate', true)
export const useDecideItem = (orgId: string) =>
  useRequirementAction<{ section: ItemSectionKey; item_id: string; decision: 'accepted' | 'rejected' | 'clear' }>(orgId, 'decisions')
export const useEditSection = (orgId: string) => useRequirementAction<{ section: SectionKey; value: unknown }>(orgId, 'sections')
export const useShareRequirement = (orgId: string) => useRequirementAction<Record<string, never>>(orgId, 'share')

export interface ConvertBody {
  confirm: true
  name?: string
  key?: string
  client_id?: string | null
  start_date?: string | null
  due_date?: string | null
  include_milestones: boolean
  include_tasks: boolean
}

export interface ConvertResult {
  project_id: string
  key: string
  name: string
  tasks: number
  milestones: number
}

export function useConvertRequirement(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ConvertBody }) =>
      api<ConvertResult>(`${base(orgId)}/requirements/${id}/convert/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: aiKeys.requirements(orgId) })
      qc.invalidateQueries({ queryKey: ['projects', orgId] })
    },
  })
}

export function useDeleteRequirement(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/requirements/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.requirements(orgId) }),
  })
}

// --- planner -----------------------------------------------------------------
export function usePlans(orgId: string, enabled = true) {
  return useQuery({
    queryKey: aiKeys.plans(orgId),
    queryFn: () => api<Paginated<ProjectPlan>>(`${base(orgId)}/plans/${qs({ page_size: 50 })}`),
    enabled,
  })
}

export function usePlan(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: [...aiKeys.plans(orgId), 'detail', id],
    queryFn: () => api<ProjectPlan>(`${base(orgId)}/plans/${id}/`),
    enabled: !!id,
  })
}

export function useGeneratePlan(orgId: string) {
  const after = useAfterAI(orgId)
  return useMutation({
    mutationFn: (body: PlanInputs) => api<ProjectPlan>(`${base(orgId)}/plans/generate/`, { method: 'POST', body }),
    onSuccess: () => after([...aiKeys.plans(orgId)]),
  })
}

export interface ApplyBody {
  confirm: true
  project_id?: string | null
  name?: string
  key?: string
  client_id?: string | null
  start_date?: string | null
  assignments: Record<string, string | null>
}

export function useApplyPlan(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ApplyBody }) =>
      api<{ project_id: string; key: string; name: string }>(`${base(orgId)}/plans/${id}/apply/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: aiKeys.plans(orgId) })
      qc.invalidateQueries({ queryKey: ['projects', orgId] })
      qc.invalidateQueries({ queryKey: ['tasks', orgId] })
    },
  })
}

export function useDiscardPlan(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<ProjectPlan>(`${base(orgId)}/plans/${id}/discard/`, { method: 'POST', body: {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.plans(orgId) }),
  })
}

// --- communication -----------------------------------------------------------
export function useDrafts(orgId: string) {
  return useQuery({
    queryKey: aiKeys.drafts(orgId),
    queryFn: () => api<Paginated<CommunicationDraft>>(`${base(orgId)}/communication/${qs({ page_size: 50 })}`),
  })
}

export function useGenerateDraft(orgId: string) {
  const after = useAfterAI(orgId)
  return useMutation({
    mutationFn: (body: DraftInput) => api<CommunicationDraft>(`${base(orgId)}/communication/generate/`, { method: 'POST', body }),
    onSuccess: () => after([...aiKeys.drafts(orgId)]),
  })
}

export function useSaveDraft(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; subject: string; body: string }) =>
      api<CommunicationDraft>(`${base(orgId)}/communication/${id}/`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.drafts(orgId) }),
  })
}

export function useApproveDraft(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<CommunicationDraft>(`${base(orgId)}/communication/${id}/approve/`, { method: 'POST', body: {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.drafts(orgId) }),
  })
}

export function useDeleteDraft(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/communication/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.drafts(orgId) }),
  })
}

// --- assistant ---------------------------------------------------------------
export function useConversations(orgId: string) {
  return useQuery({
    queryKey: aiKeys.conversations(orgId),
    queryFn: () => api<Paginated<Conversation>>(`${base(orgId)}/assistant/conversations/${qs({ page_size: 50 })}`),
  })
}

export function useConversation(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: [...aiKeys.conversations(orgId), 'detail', id],
    queryFn: () => api<ConversationDetail>(`${base(orgId)}/assistant/conversations/${id}/`),
    enabled: !!id,
  })
}

export function useChat(orgId: string) {
  const after = useAfterAI(orgId)
  return useMutation({
    mutationFn: (body: { conversation_id?: string | null; message: string }) =>
      api<ChatResult>(`${base(orgId)}/assistant/chat/`, { method: 'POST', body }),
    onSuccess: () => after([...aiKeys.conversations(orgId)]),
  })
}

export function useResolveAction(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ messageId, decision }: { messageId: string; decision: 'confirm' | 'cancel' }) =>
      api<AIMessage>(`${base(orgId)}/assistant/actions/${messageId}/${decision}/`, { method: 'POST', body: {} }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: aiKeys.conversations(orgId) })
      qc.invalidateQueries({ queryKey: ['tasks', orgId] })
      qc.invalidateQueries({ queryKey: ['projects', orgId] })
    },
  })
}

export function useDeleteConversation(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/assistant/conversations/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.conversations(orgId) }),
  })
}
