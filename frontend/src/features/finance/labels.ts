import type { BugPriority, BugSeverity, BugStatus, InvoiceStatus, ProposalStatus } from '@/types/finance'

type Tone = 'default' | 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'outline'

export const BUG_STATUS: Record<BugStatus, { label: string; tone: Tone }> = {
  open: { label: 'Open', tone: 'info' },
  assigned: { label: 'Assigned', tone: 'default' },
  in_progress: { label: 'In progress', tone: 'default' },
  fixed: { label: 'Fixed', tone: 'success' },
  retesting: { label: 'Retesting', tone: 'warning' },
  closed: { label: 'Closed', tone: 'neutral' },
  reopened: { label: 'Reopened', tone: 'danger' },
}

export const SEVERITY: Record<BugSeverity, { label: string; tone: Tone }> = {
  critical: { label: 'Critical', tone: 'danger' },
  high: { label: 'High', tone: 'warning' },
  medium: { label: 'Medium', tone: 'info' },
  low: { label: 'Low', tone: 'neutral' },
}

export const BUG_PRIORITY: Record<BugPriority, string> = { low: 'Low', medium: 'Medium', high: 'High', urgent: 'Urgent' }

export const INVOICE_STATUS: Record<InvoiceStatus, { label: string; tone: Tone }> = {
  draft: { label: 'Draft', tone: 'neutral' },
  sent: { label: 'Sent', tone: 'info' },
  partially_paid: { label: 'Partly paid', tone: 'warning' },
  paid: { label: 'Paid', tone: 'success' },
  overdue: { label: 'Overdue', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'outline' },
}

export const PROPOSAL_STATUS: Record<ProposalStatus, { label: string; tone: Tone }> = {
  draft: { label: 'Draft', tone: 'neutral' },
  sent: { label: 'Sent', tone: 'info' },
  accepted: { label: 'Accepted', tone: 'success' },
  declined: { label: 'Declined', tone: 'danger' },
  expired: { label: 'Expired', tone: 'outline' },
  withdrawn: { label: 'Withdrawn', tone: 'outline' },
}

export const PAYMENT_METHODS = [
  { value: 'bank_transfer', label: 'Bank transfer' },
  { value: 'cash', label: 'Cash' },
  { value: 'cheque', label: 'Cheque' },
  { value: 'mobile', label: 'Mobile money' },
  { value: 'other', label: 'Other' },
] as const

/** Clients reach invoices and proposals under /app/portal; the team under /app/invoices and /app/proposals. */
export function invoicePath(isClient: boolean, id: string) {
  return isClient ? `/app/portal/invoices/${id}` : `/app/invoices/${id}`
}

export function proposalPath(isClient: boolean, id: string) {
  return isClient ? `/app/portal/proposals/${id}` : `/app/proposals/${id}`
}
