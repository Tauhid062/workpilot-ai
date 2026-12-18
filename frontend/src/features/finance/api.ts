import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type { Invoice, InvoiceDetail, InvoiceInput, InvoiceSummary, PaymentMethod, Proposal } from '@/types/finance'

const base = (orgId: string) => `/organizations/${orgId}`
type Params = Record<string, string | number | undefined>

// ---- Invoices -------------------------------------------------------------

export function useInvoices(orgId: string, params: Params = {}) {
  return useQuery({
    queryKey: ['invoices', orgId, params],
    queryFn: () => api<Paginated<Invoice>>(`${base(orgId)}/invoices/${qs(params)}`),
    placeholderData: keepPreviousData,
  })
}

export function useInvoiceSummary(orgId: string) {
  return useQuery({ queryKey: ['invoices', orgId, 'summary'], queryFn: () => api<InvoiceSummary>(`${base(orgId)}/invoices/summary/`) })
}

export function useInvoice(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: ['invoices', orgId, 'detail', id],
    queryFn: () => api<InvoiceDetail>(`${base(orgId)}/invoices/${id}/`),
    enabled: !!id,
  })
}

export function useSaveInvoice(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<InvoiceInput> }) =>
      id
        ? api<InvoiceDetail>(`${base(orgId)}/invoices/${id}/`, { method: 'PATCH', body })
        : api<InvoiceDetail>(`${base(orgId)}/invoices/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invoices', orgId] }),
  })
}

export function useInvoiceAction(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, action, body }: { id: string; action: 'send' | 'cancel' | 'simulate-payment' | 'payments'; body?: unknown }) =>
      api<InvoiceDetail>(`${base(orgId)}/invoices/${id}/${action}/`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['invoices', orgId] })
      qc.invalidateQueries({ queryKey: ['analytics', orgId] })
    },
  })
}

export function useDeleteInvoice(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/invoices/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invoices', orgId] }),
  })
}

export function useDeletePayment(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ invoice, payment }: { invoice: string; payment: string }) =>
      api<InvoiceDetail>(`${base(orgId)}/invoices/${invoice}/payments/${payment}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invoices', orgId] }),
  })
}

export type PaymentInput = { amount: string; method: Exclude<PaymentMethod, 'simulated'>; reference?: string; note?: string; paid_at?: string }

// ---- Proposals ------------------------------------------------------------

export function useProposals(orgId: string, params: Params = {}) {
  return useQuery({
    queryKey: ['proposals', orgId, params],
    queryFn: () => api<Paginated<Proposal>>(`${base(orgId)}/proposals/${qs(params)}`),
    placeholderData: keepPreviousData,
  })
}

export function useProposal(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: ['proposals', orgId, 'detail', id],
    queryFn: () => api<Proposal>(`${base(orgId)}/proposals/${id}/`),
    enabled: !!id,
  })
}

export function useGenerateProposal(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { client: string; project?: string | null; brief?: string; budget?: string | null; currency?: string }) =>
      api<Proposal>(`${base(orgId)}/proposals/generate/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['proposals', orgId] }),
  })
}

export function useSaveProposal(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Record<string, unknown> }) =>
      id
        ? api<Proposal>(`${base(orgId)}/proposals/${id}/`, { method: 'PATCH', body })
        : api<Proposal>(`${base(orgId)}/proposals/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['proposals', orgId] }),
  })
}

export function useProposalAction(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, action, body }: { id: string; action: 'send' | 'withdraw' | 'decide'; body?: unknown }) =>
      api<Proposal>(`${base(orgId)}/proposals/${id}/${action}/`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['proposals', orgId] }),
  })
}

export function useInvoiceFromProposal(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<{ id: string; number: string }>(`${base(orgId)}/proposals/${id}/create-invoice/`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['proposals', orgId] })
      qc.invalidateQueries({ queryKey: ['invoices', orgId] })
    },
  })
}
