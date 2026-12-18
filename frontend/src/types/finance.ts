import type { ClientMini, UserMini } from './work'

export interface ProjectRef {
  id: string
  name: string
  key: string
}

// ---- Bugs -----------------------------------------------------------------

export type BugSeverity = 'critical' | 'high' | 'medium' | 'low'
export type BugPriority = 'low' | 'medium' | 'high' | 'urgent'
export type BugStatus = 'open' | 'assigned' | 'in_progress' | 'fixed' | 'retesting' | 'closed' | 'reopened'

export interface TestCase {
  title: string
  steps: string[]
  expected: string
}

export interface Bug {
  id: string
  code: string
  number: number
  project: ProjectRef
  task: string | null
  task_code: string | null
  title: string
  description: string
  steps_to_reproduce: string
  expected_result: string
  actual_result: string
  environment: string
  severity: BugSeverity
  priority: BugPriority
  status: BugStatus
  reporter: UserMini
  assignee: UserMini | null
  resolution: string
  duplicate_of: string | null
  duplicate_of_code: string | null
  test_cases: TestCase[]
  fixed_at: string | null
  closed_at: string | null
  attachment_count: number
  allowed_statuses: BugStatus[]
  can_edit: boolean
  created_at: string
  updated_at: string
}

export interface BugAttachment {
  id: string
  original_name: string
  size: number
  url: string
  created_at: string
}

export interface BugDetail extends Bug {
  attachments: BugAttachment[]
  activity: { id: string; actor: UserMini | null; verb: string; meta: Record<string, unknown>; created_at: string }[]
}

export interface BugInput {
  test_cases?: TestCase[]
  project: string
  title: string
  description?: string
  steps_to_reproduce?: string
  expected_result?: string
  actual_result?: string
  environment?: string
  severity: BugSeverity
  priority: BugPriority
  assignee?: string | null
}

// ---- Money ----------------------------------------------------------------

export interface LineItem {
  id?: string
  description: string
  quantity: string
  unit_price: string
  amount?: string
}

export type InvoiceStatus = 'draft' | 'sent' | 'partially_paid' | 'paid' | 'overdue' | 'cancelled'
export type PaymentMethod = 'bank_transfer' | 'cash' | 'cheque' | 'mobile' | 'other' | 'simulated' | 'card'

export interface Payment {
  id: string
  amount: string
  method: PaymentMethod
  method_label: string
  reference: string
  paid_at: string
  note: string
  is_simulated: boolean
  recorded_by: UserMini | null
  created_at: string
}

export interface Invoice {
  id: string
  number: string
  client: ClientMini
  project: ProjectRef | null
  proposal: string | null
  proposal_number: string | null
  issue_date: string
  due_date: string
  currency: string
  status: InvoiceStatus
  discount_type: 'percent' | 'amount'
  discount_value: string
  tax_rate: string
  subtotal: string
  discount_total: string
  tax_total: string
  total: string
  amount_paid: string
  balance_due: string
  sent_at: string | null
  paid_at: string | null
  has_simulated_payments: boolean
  created_at: string
  updated_at: string
}

export interface InvoiceDetail extends Invoice {
  notes: string
  terms: string
  items: LineItem[]
  payments: Payment[]
}

export interface InvoiceInput {
  client: string
  project?: string | null
  issue_date?: string
  due_date?: string
  currency?: string
  discount_type?: 'percent' | 'amount'
  discount_value?: string
  tax_rate?: string
  notes?: string
  terms?: string
  items: { description: string; quantity: string; unit_price: string }[]
}

export interface InvoiceSummary {
  by_currency: Record<string, { count: number; total: string; paid: string; due: string }>
  overdue_count: number
  payments_mode: 'simulated' | 'stripe' | 'off'
}

export type ProposalStatus = 'draft' | 'sent' | 'accepted' | 'declined' | 'expired' | 'withdrawn'

export interface Proposal {
  id: string
  number: string
  client: ClientMini
  project: ProjectRef | null
  requirement: string | null
  requirement_title: string | null
  title: string
  summary: string
  scope: string
  deliverables: { title: string; description: string }[]
  timeline: { phase: string; duration_weeks: number; description: string }[]
  pricing: LineItem[]
  currency: string
  total: string
  terms: string
  valid_until: string | null
  status: ProposalStatus
  sent_at: string | null
  decided_at: string | null
  decided_by: UserMini | null
  client_note: string
  ai_generated: boolean
  provider: string
  model_name: string
  is_demo: boolean
  created_at: string
  updated_at: string
}

// ---- Analytics ------------------------------------------------------------

export interface Money {
  currency: string
  amount: string
}

export interface AnalyticsOverview {
  from: string
  to: string
  revenue: {
    received: Money[]
    simulated_received: Money[]
    monthly: { month: string; by_currency: Record<string, string> }[]
    invoiced: Money[]
    invoices_issued: number
    outstanding: Money[]
    outstanding_count: number
    overdue: Money[]
    overdue_count: number
  }
  projects: {
    by_status: Record<string, number>
    completed: number
    completed_with_due_date: number
    completed_on_time: number
    on_time_rate: number | null
    past_due_and_open: number
    started: number
  }
  tasks: {
    created: number
    completed: number
    completion_rate: number | null
    completed_late: number
    average_days_late: number | null
    on_time_rate: number | null
    overdue_now: number
    open_now: number
  }
  bugs: { reported: number; fixed: number; open_by_severity: Record<BugSeverity, number> }
  workload: { user_id: string; name: string; role: string; open_tasks: number; overdue_tasks: number; completed: number; open_estimate_hours: string }[]
  clients: { client_id: string; name: string; projects: number; active_projects: number; paid_in_range: Record<string, string>; outstanding: Record<string, string> }[]
}

// ---- Billing --------------------------------------------------------------

export type PlanCode = 'free' | 'freelancer' | 'professional' | 'agency' | 'enterprise'
export type LimitKey = 'members' | 'projects' | 'active_workflows' | 'ai_tokens'

export interface Plan {
  code: PlanCode
  name: string
  price: string | null
  currency: string
  self_serve: boolean
  limits: Record<LimitKey, number | null>
  features: string[]
  blurb: string
}

export interface BillingSummary {
  plan: PlanCode
  plan_name: string
  limits: Record<LimitKey, number | null>
  features: string[]
  usage: Record<LimitKey, number>
  period: { start: string; end: string }
  is_simulated: boolean
  payments_mode: 'simulated' | 'stripe' | 'off'
  plans: Plan[]
  feature_labels: Record<string, string>
}

export interface BillingRecord {
  id: string
  kind: 'plan_change' | 'charge' | 'admin_change'
  from_plan: string
  plan: string
  amount: string
  currency: string
  period_start: string | null
  period_end: string | null
  description: string
  is_simulated: boolean
  created_at: string
}

// ---- Notifications --------------------------------------------------------

export interface NotificationPreference {
  kind: string
  label: string
  in_app: boolean
  email: boolean
}
