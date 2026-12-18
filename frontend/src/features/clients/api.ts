import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type { Client, ClientInput, ClientRequest, Portal } from '@/types/work'

const base = (orgId: string) => `/organizations/${orgId}`

export function useClients(orgId: string, params: Record<string, string | number | undefined> = {}, enabled = true) {
  return useQuery({
    queryKey: ['clients', orgId, params],
    queryFn: () => api<Paginated<Client>>(`${base(orgId)}/clients/${qs(params)}`),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useClient(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: ['clients', orgId, 'detail', id],
    queryFn: () => api<Client>(`${base(orgId)}/clients/${id}/`),
    enabled: !!id,
  })
}

export function useSaveClient(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<ClientInput> }) =>
      id
        ? api<Client>(`${base(orgId)}/clients/${id}/`, { method: 'PATCH', body })
        : api<Client>(`${base(orgId)}/clients/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['clients', orgId] })
      qc.invalidateQueries({ queryKey: ['projects', orgId] })
    },
  })
}

export function useDeleteClient(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/clients/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['clients', orgId] }),
  })
}

export function useClientRequests(orgId: string, params: Record<string, string | undefined> = {}, enabled = true) {
  return useQuery({
    queryKey: ['client-requests', orgId, params],
    queryFn: () => api<Paginated<ClientRequest>>(`${base(orgId)}/client-requests/${qs({ page_size: 50, ...params })}`),
    enabled,
  })
}

export function useSubmitRequest(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { client: string; project?: string | null; kind: ClientRequest['kind']; title: string; description?: string }) =>
      api<ClientRequest>(`${base(orgId)}/client-requests/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['client-requests', orgId] })
      qc.invalidateQueries({ queryKey: ['portal', orgId] })
    },
  })
}

export function useAnswerRequest(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; status: 'accepted' | 'declined'; response?: string }) =>
      api<ClientRequest>(`${base(orgId)}/client-requests/${id}/answer/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['client-requests', orgId] })
      qc.invalidateQueries({ queryKey: ['clients', orgId] })
    },
  })
}

export function usePortal(orgId: string) {
  return useQuery({ queryKey: ['portal', orgId], queryFn: () => api<Portal>(`${base(orgId)}/portal/`) })
}
