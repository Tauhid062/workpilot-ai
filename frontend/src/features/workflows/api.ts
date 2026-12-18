import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type {
  AppNotification,
  Approval,
  Execution,
  ExecutionDetail,
  Graph,
  Issue,
  RecordOption,
  Registry,
  Template,
  WorkflowDetail,
  WorkflowInput,
  WorkflowSummary,
} from '@/types/workflows'

const base = (orgId: string) => `/organizations/${orgId}`

export const wfKeys = {
  all: (orgId: string) => ['workflows', orgId] as const,
  list: (orgId: string) => ['workflows', orgId, 'list'] as const,
  detail: (orgId: string, id: string) => ['workflows', orgId, 'detail', id] as const,
  runs: (orgId: string, id: string, errors: boolean) => ['workflows', orgId, 'runs', id, errors] as const,
  run: (orgId: string, id: string) => ['workflows', orgId, 'run', id] as const,
  approvals: (orgId: string, status: string) => ['workflows', orgId, 'approvals', status] as const,
  notifications: (orgId: string) => ['notifications', orgId] as const,
}

export function useRegistry(orgId: string) {
  return useQuery({ queryKey: ['workflows', orgId, 'registry'], queryFn: () => api<Registry>(`${base(orgId)}/workflows/registry/`), staleTime: Infinity })
}

export function useTemplates(orgId: string) {
  return useQuery({ queryKey: ['workflows', orgId, 'templates'], queryFn: () => api<Template[]>(`${base(orgId)}/workflows/templates/`), staleTime: Infinity })
}

export function useWorkflows(orgId: string) {
  return useQuery({ queryKey: wfKeys.list(orgId), queryFn: () => api<WorkflowSummary[]>(`${base(orgId)}/workflows/`) })
}

export function useWorkflow(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: wfKeys.detail(orgId, id ?? ''),
    queryFn: () => api<WorkflowDetail>(`${base(orgId)}/workflows/${id}/`),
    enabled: !!id,
  })
}

function useSetWorkflow(orgId: string) {
  const qc = useQueryClient()
  return (wf: WorkflowDetail) => {
    qc.setQueryData(wfKeys.detail(orgId, wf.id), wf)
    qc.invalidateQueries({ queryKey: wfKeys.list(orgId) })
  }
}

export function useCreateWorkflow(orgId: string) {
  const set = useSetWorkflow(orgId)
  return useMutation({
    mutationFn: (body: WorkflowInput & { name: string }) => api<WorkflowDetail>(`${base(orgId)}/workflows/`, { method: 'POST', body }),
    onSuccess: set,
  })
}

export function useFromTemplate(orgId: string) {
  const set = useSetWorkflow(orgId)
  return useMutation({
    mutationFn: (key: string) => api<WorkflowDetail>(`${base(orgId)}/workflows/from-template/`, { method: 'POST', body: { key } }),
    onSuccess: set,
  })
}

export function useSaveWorkflow(orgId: string, id: string) {
  const set = useSetWorkflow(orgId)
  return useMutation({
    mutationFn: (body: WorkflowInput) => api<WorkflowDetail>(`${base(orgId)}/workflows/${id}/`, { method: 'PATCH', body }),
    onSuccess: set,
  })
}

export function useWorkflowAction(orgId: string, action: 'activate' | 'deactivate' | 'duplicate') {
  const set = useSetWorkflow(orgId)
  return useMutation({
    mutationFn: (id: string) => api<WorkflowDetail>(`${base(orgId)}/workflows/${id}/${action}/`, { method: 'POST' }),
    onSuccess: set,
  })
}

export function useDeleteWorkflow(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/workflows/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: wfKeys.list(orgId) }),
  })
}

export function useValidateGraph(orgId: string) {
  return useMutation({
    mutationFn: (graph: Graph) => api<{ valid: boolean; issues: Issue[] }>(`${base(orgId)}/workflows/validate/`, { method: 'POST', body: { graph } }),
  })
}

export function useTestRecords(orgId: string, trigger: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ['workflows', orgId, 'records', trigger],
    queryFn: () => api<RecordOption[]>(`${base(orgId)}/workflows/records/${qs({ trigger })}`),
    enabled: enabled && !!trigger,
  })
}

export function useTestWorkflow(orgId: string, id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { graph: Graph; record_id: string | null }) =>
      api<ExecutionDetail>(`${base(orgId)}/workflows/${id}/test/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['workflows', orgId, 'runs', id] }),
  })
}

export function useWorkflowRuns(orgId: string, id: string, errorsOnly: boolean) {
  return useQuery({
    queryKey: wfKeys.runs(orgId, id, errorsOnly),
    queryFn: () => api<Execution[]>(`${base(orgId)}/workflows/${id}/executions/${qs({ errors: errorsOnly ? 1 : undefined })}`),
    // Runs move on in the background; keep the list fresh while it is open.
    refetchInterval: 15_000,
  })
}

export function useRun(orgId: string, id: string | null) {
  return useQuery({
    queryKey: wfKeys.run(orgId, id ?? ''),
    queryFn: () => api<ExecutionDetail>(`${base(orgId)}/workflow-runs/${id}/`),
    enabled: !!id,
  })
}

export function useRunAction(orgId: string, action: 'retry' | 'cancel') {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<Execution>(`${base(orgId)}/workflow-runs/${id}/${action}/`, { method: 'POST' }),
    onSuccess: (run) => {
      qc.invalidateQueries({ queryKey: wfKeys.run(orgId, run.id) })
      qc.invalidateQueries({ queryKey: ['workflows', orgId, 'runs', run.workflow] })
    },
  })
}

export function useApprovals(orgId: string, status: 'pending' | 'decided', enabled = true) {
  return useQuery({
    queryKey: wfKeys.approvals(orgId, status),
    queryFn: () => api<Approval[]>(`${base(orgId)}/workflow-approvals/${qs({ status })}`),
    enabled,
  })
}

export function useDecideApproval(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, approve, note }: { id: string; approve: boolean; note: string }) =>
      api<Approval>(`${base(orgId)}/workflow-approvals/${id}/${approve ? 'approve' : 'reject'}/`, { method: 'POST', body: { note } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['workflows', orgId, 'approvals'] })
      qc.invalidateQueries({ queryKey: ['workflows', orgId, 'runs'] })
      qc.invalidateQueries({ queryKey: wfKeys.notifications(orgId) })
    },
  })
}

// --- notifications -------------------------------------------------------------
export function useUnreadCount(orgId: string | undefined) {
  return useQuery({
    queryKey: [...wfKeys.notifications(orgId ?? ''), 'count'],
    queryFn: () => api<{ unread: number }>(`${base(orgId!)}/notifications/unread_count/`),
    enabled: !!orgId,
    refetchInterval: 60_000,
  })
}

export function useNotifications(orgId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: [...wfKeys.notifications(orgId ?? ''), 'list'],
    queryFn: () => api<Paginated<AppNotification>>(`${base(orgId!)}/notifications/${qs({ page_size: 20 })}`),
    enabled: enabled && !!orgId,
  })
}

export function useMarkRead(orgId: string | undefined) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string | 'all') =>
      api<unknown>(id === 'all' ? `${base(orgId!)}/notifications/read_all/` : `${base(orgId!)}/notifications/${id}/read/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: wfKeys.notifications(orgId ?? '') }),
  })
}
