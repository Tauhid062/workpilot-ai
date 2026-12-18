import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'

export interface Thread {
  id: string
  subject: string
  project: { id: string; name: string; key: string; client_name: string }
  last_message_at: string
  unread_count: number
  message_count: number
  last_message: { body: string; author_name: string; created_at: string } | null
  created_at: string
}
export interface ThreadMessage {
  id: string
  body: string
  author: { id: string; full_name: string } | null
  is_mine: boolean
  author_is_client: boolean
  created_at: string
}

const base = (orgId: string) => `/organizations/${orgId}/message-threads`

export function useThreads(orgId: string, params: Record<string, string | undefined> = {}) {
  return useQuery({
    queryKey: ['messages', orgId, 'threads', params],
    queryFn: () => api<Paginated<Thread>>(`${base(orgId)}/${qs(params)}`),
    placeholderData: keepPreviousData,
  })
}

export function useThreadMessages(orgId: string, threadId: string | null) {
  return useQuery({
    queryKey: ['messages', orgId, 'thread', threadId],
    queryFn: () => api<ThreadMessage[]>(`${base(orgId)}/${threadId}/messages/`),
    enabled: !!threadId,
    refetchInterval: 15_000,
  })
}

export function useStartThread(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { project: string; subject: string; body: string }) => api<Thread>(`${base(orgId)}/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['messages', orgId] }),
  })
}

export function usePostMessage(orgId: string, threadId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: string) => api<ThreadMessage>(`${base(orgId)}/${threadId}/messages/`, { method: 'POST', body: { body } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['messages', orgId] }),
  })
}
