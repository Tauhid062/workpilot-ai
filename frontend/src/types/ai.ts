import type { UserMini } from './work'

export interface Ref {
  id: string
  name: string
}
export interface ProjectRef extends Ref {
  key: string
}

/** Which engine wrote a result. Demo results are built from rules, not by a model. */
export interface AIMeta {
  provider: string
  model_name: string
  is_demo: boolean
}

export interface AIStatus {
  provider: string
  model: string
  demo: boolean
  configured: boolean
  monthly_token_limit: number
  month_tokens: number
}

// --- requirement analyzer ----------------------------------------------------
export type MoSCoW = 'must' | 'should' | 'could'
export type Level = 'low' | 'medium' | 'high'
export type AIPriority = 'low' | 'medium' | 'high' | 'urgent'

export interface RequirementAnalysis {
  overview: { summary: string; project_type: string; target_users: string[] }
  functional_requirements: { id: string; title: string; description: string; priority: MoSCoW }[]
  non_functional_requirements: { id: string; category: string; requirement: string }[]
  tech_stack: { id: string; layer: string; choice: string; reason: string }[]
  modules: { id: string; name: string; description: string }[]
  phases: { id: string; name: string; goal: string; duration_weeks_estimate: number }[]
  tasks: { id: string; title: string; module: string; phase: string; estimate_hours: number; priority: AIPriority }[]
  milestones: { id: string; title: string; description: string; phase: string }[]
  risks: { id: string; risk: string; impact: Level; mitigation: string }[]
  missing_requirements: string[]
  client_questions: string[]
}
export type SectionKey = keyof RequirementAnalysis
export type ItemSectionKey = Exclude<SectionKey, 'overview'>
export type Decision = 'accepted' | 'rejected'

export type RequirementStatus = 'draft' | 'shared' | 'converted' | 'archived'

export interface RequirementSummary extends AIMeta {
  id: string
  title: string
  status: RequirementStatus
  client: Ref | null
  client_request: string | null
  converted_project: ProjectRef | null
  created_by: UserMini | null
  created_at: string
  updated_at: string
}
export interface Requirement extends RequirementSummary {
  input_text: string
  analysis: RequirementAnalysis
  decisions: Partial<Record<ItemSectionKey, Record<string, Decision>>>
}

// --- planner -----------------------------------------------------------------
export interface PlanTask {
  key: string
  title: string
  phase: string
  role: string
  skills: string[]
  estimate_days: number
  depends_on: string[]
  priority: AIPriority
}
export interface ProjectPlanBody {
  summary: string
  assumptions: string[]
  roadmap: { phase: string; goal: string; start_week: number; end_week: number }[]
  milestones: { title: string; phase: string; week_estimate: number }[]
  tasks: PlanTask[]
  roles: { role: string; count: number; why: string }[]
  risks: { risk: string; likelihood: Level; impact: Level; mitigation: string }[]
  timeline_note: string
  budget_note: string
}
export interface PlanInputs {
  title?: string
  description?: string
  requirements?: string
  team_size?: number | null
  skills?: string[]
  budget?: string | number | null
  currency?: string
  start_date?: string | null
  deadline?: string | null
  project_id?: string | null
  requirement_id?: string | null
}
export interface AssigneeSuggestion {
  user_id: string
  name: string
  reason: string
}
export interface ProjectPlan extends AIMeta {
  id: string
  title: string
  status: 'draft' | 'applied' | 'discarded'
  inputs: PlanInputs
  plan: ProjectPlanBody
  project: ProjectRef | null
  requirement: string | null
  applied_project: ProjectRef | null
  applied_at: string | null
  created_by: UserMini | null
  assignee_suggestions: Record<string, AssigneeSuggestion>
  created_at: string
  updated_at: string
}

// --- communication -----------------------------------------------------------
export type DraftKind = 'email' | 'client_update' | 'progress_summary' | 'meeting_agenda' | 'meeting_notes' | 'follow_up' | 'rewrite'
export type DraftTone = 'professional' | 'friendly' | 'formal' | 'concise'
export interface DraftInput {
  kind: DraftKind
  tone: DraftTone
  project_id?: string | null
  client_id?: string | null
  recipient_name?: string
  instructions?: string
  source_text?: string
}
export interface CommunicationDraft extends AIMeta {
  id: string
  kind: DraftKind
  tone: DraftTone
  subject: string
  body: string
  key_points: string[]
  status: 'draft' | 'approved'
  inputs: Record<string, unknown>
  project: ProjectRef | null
  client: Ref | null
  approved_by: UserMini | null
  approved_at: string | null
  created_at: string
  updated_at: string
}

// --- assistant ---------------------------------------------------------------
export interface Source {
  type: 'project' | 'task' | 'member' | string
  id: string
  label: string
  project_id?: string
}
export interface PendingAction {
  type: 'create_task' | 'update_task_status' | string
  summary: string
  params: Record<string, unknown>
  status: 'pending' | 'confirmed' | 'cancelled' | 'failed'
  result: Record<string, unknown> | null
}
export interface AIMessage extends AIMeta {
  id: string
  role: 'user' | 'assistant'
  content: string
  tool_calls: { name: string; input: Record<string, unknown>; ok: boolean }[]
  sources: Source[]
  pending_action: PendingAction | null
  created_at: string
}
export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
}
export interface ConversationDetail extends Conversation {
  messages: AIMessage[]
}
export interface ChatResult {
  conversation: Conversation
  message: AIMessage
}

// --- usage -------------------------------------------------------------------
export interface UsageTotals {
  calls: number
  failed: number
  demo: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens?: number
}
export interface AIUsageSummary {
  since: string
  limit: number
  totals: UsageTotals
  by_feature: { feature: string; calls: number; input_tokens: number | null; output_tokens: number | null }[]
  by_user: { user__id: string; user__full_name: string; calls: number; tokens: number | null }[]
}
