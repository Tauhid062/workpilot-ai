import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'

const org = (orgId: string) => `/organizations/${orgId}`

export interface EmailStatus { backend: string; delivers: boolean; from_email: string; host: string }
export interface IntegrationsOverview {
  github: {
    configured: boolean
    connected: boolean
    status: 'connected' | 'error' | null
    account_login: string
    last_error: string
    connected_at: string | null
    webhooks_enabled: boolean
    callback_url: string
    webhook_url: string
    repository_count: number
  }
  payments: { mode: 'simulated' | 'stripe' | 'off'; webhook_url: string }
  email: EmailStatus
}
export interface Repository {
  id: string
  github_id: number
  full_name: string
  html_url: string
  is_private: boolean
  default_branch: string
  project: { id: string; name: string; key: string } | null
  live_updates: boolean
  last_synced_at: string | null
  last_event_at: string | null
  activity_count: number
  note?: string
}
export interface AvailableRepo { github_id: number; full_name: string; private: boolean; html_url: string; description: string; linked: boolean }
export type ActivityKind = 'commit' | 'pull_request' | 'issue'
export interface GitHubActivity {
  id: string
  kind: ActivityKind
  external_id: string
  number: number | null
  title: string
  url: string
  author: string
  state: string
  occurred_at: string
  repository: string
  tasks: { id: string; code: string; title: string; project_id: string }[]
}
export interface CalendarFeedInfo { exists: boolean; created_at?: string | null; last_fetched_at?: string | null; url?: string }
export interface Delivery { id: string; draft: string; recipients: string[]; subject: string; status: 'sent' | 'failed'; error: string; backend: string; sent_by_name: string; created_at: string }

const key = (orgId: string) => ['integrations', orgId]

export function useIntegrations(orgId: string) {
  return useQuery({ queryKey: key(orgId), queryFn: () => api<IntegrationsOverview>(`${org(orgId)}/integrations/`) })
}

export function useConnectGitHub(orgId: string) {
  return useMutation({ mutationFn: () => api<{ authorize_url: string }>(`${org(orgId)}/integrations/github/connect/`, { method: 'POST' }) })
}

export function useDisconnectGitHub(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(`${org(orgId)}/integrations/github/disconnect/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key(orgId) }),
  })
}

export function useRepositories(orgId: string, enabled = true) {
  return useQuery({
    queryKey: [...key(orgId), 'repos'],
    queryFn: () => api<Repository[]>(`${org(orgId)}/integrations/github/repositories/`),
    enabled,
  })
}

export function useAvailableRepos(orgId: string, enabled: boolean) {
  return useQuery({
    queryKey: [...key(orgId), 'available'],
    queryFn: () => api<AvailableRepo[]>(`${org(orgId)}/integrations/github/available/`),
    enabled,
  })
}

export function useLinkRepo(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { full_name: string; project?: string | null }) =>
      api<Repository>(`${org(orgId)}/integrations/github/repositories/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key(orgId) }),
  })
}

export function useUpdateRepo(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, project }: { id: string; project: string | null }) =>
      api<Repository>(`${org(orgId)}/integrations/github/repositories/${id}/`, { method: 'PATCH', body: { project } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key(orgId) }),
  })
}

export function useUnlinkRepo(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${org(orgId)}/integrations/github/repositories/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key(orgId) }),
  })
}

export function useSyncRepo(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<{ counts: Record<string, number>; repository: Repository }>(`${org(orgId)}/integrations/github/repositories/${id}/sync/`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: key(orgId) })
      qc.invalidateQueries({ queryKey: ['github-activity', orgId] })
    },
  })
}

export function useGitHubActivity(orgId: string, params: { project?: string; task?: string; kind?: string }) {
  return useQuery({
    queryKey: ['github-activity', orgId, params],
    queryFn: () => api<GitHubActivity[]>(`${org(orgId)}/github-activity/${qs(params)}`),
  })
}

export function useCalendarFeed(orgId: string) {
  return useQuery({ queryKey: ['calendar-feed', orgId], queryFn: () => api<CalendarFeedInfo>(`${org(orgId)}/calendar-feed/`) })
}

export function useCreateCalendarFeed(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<CalendarFeedInfo>(`${org(orgId)}/calendar-feed/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calendar-feed', orgId] }),
  })
}

export function useRevokeCalendarFeed(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(`${org(orgId)}/calendar-feed/revoke/`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calendar-feed', orgId] }),
  })
}

export function useDraftRecipients(orgId: string, draftId: string | null) {
  return useQuery({
    queryKey: ['email', orgId, 'recipients', draftId],
    queryFn: () => api<{ client: string; recipients: string[] } & EmailStatus>(`${org(orgId)}/email/drafts/${draftId}/recipients/`),
    enabled: !!draftId,
  })
}

export function useDeliveries(orgId: string, draftId: string | null) {
  return useQuery({
    queryKey: ['email', orgId, 'deliveries', draftId],
    queryFn: () => api<Delivery[]>(`${org(orgId)}/email/deliveries/${qs({ draft: draftId ?? undefined })}`),
    enabled: !!draftId,
  })
}

export function useSendDraftEmail(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ draftId, recipients }: { draftId: string; recipients: string[] }) =>
      api<Delivery>(`${org(orgId)}/email/drafts/${draftId}/send/`, { method: 'POST', body: { recipients } }),
    onSettled: () => qc.invalidateQueries({ queryKey: ['email', orgId] }),
  })
}

export function useInvoiceCheckout(orgId: string) {
  return useMutation({
    mutationFn: (invoiceId: string) =>
      api<{ checkout_url: string; session_id: string }>(`${org(orgId)}/payments/invoices/${invoiceId}/checkout/`, { method: 'POST' }),
  })
}
