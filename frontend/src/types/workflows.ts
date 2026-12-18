import type { UserMini } from './work'

export type NodeKind = 'trigger' | 'condition' | 'control' | 'action'
export type FieldType = 'text' | 'textarea' | 'select' | 'number' | 'time' | 'project' | 'user' | 'field_path'

export interface ShowIf {
  field: string
  equals: string[]
}

export interface FieldSpec {
  name: string
  label: string
  type: FieldType
  required: boolean
  help?: string
  options?: { value: string; label: string }[]
  default?: string | number
  min?: number
  max?: number
  max_length?: number
  /** Text that can use {{placeholders}}. They are only substituted, never run. */
  templated?: boolean
  show_if?: ShowIf
}

export interface NodeDef {
  type: string
  kind: NodeKind
  label: string
  description: string
  icon: string
  fields: FieldSpec[]
  outputs: string[]
  available: boolean
  available_note: string
  always_needs_approval: boolean
  needs_approval_when: ShowIf | null
  objects: string[]
  field_paths: string[]
}

export interface Registry {
  nodes: NodeDef[]
  run_variables: Record<string, string>
  limits: { nodes: number; edges: number }
}

export type ConfigValue = string | number | null
export interface GraphNode {
  id: string
  type: string
  config: Record<string, ConfigValue>
  position: { x: number; y: number }
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  sourceHandle: string
}

export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface Issue {
  level: 'error' | 'warning'
  code: string
  message: string
  node_id?: string
  field?: string
}

export interface WorkflowSummary {
  id: string
  name: string
  description: string
  trigger_type: string
  trigger_label: string
  is_active: boolean
  version: number
  run_as: UserMini | null
  activated_at: string | null
  last_run_at: string | null
  created_at: string
  updated_at: string
  runs_7d: number
  failed_7d: number
  waiting: number
}

export interface WorkflowDetail extends WorkflowSummary {
  graph: Graph
  max_attempts: number
  retry_delay_seconds: number
  issues: Issue[]
}

export interface WorkflowInput {
  name?: string
  description?: string
  graph?: Graph
  max_attempts?: number
  retry_delay_seconds?: number
}

export interface Template {
  key: string
  name: string
  description: string
  needs_project: boolean
  trigger_type: string
}

export type ExecutionStatus = 'queued' | 'running' | 'waiting_approval' | 'retrying' | 'succeeded' | 'failed' | 'cancelled'

export interface Execution {
  id: string
  workflow: string
  workflow_name: string
  status: ExecutionStatus
  is_test: boolean
  event_type: string
  event_label: string
  version: number
  attempts: number
  max_attempts: number
  next_retry_at: string | null
  error_message: string
  error_node: string
  triggered_by: UserMini | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface ExecutionLog {
  id: number
  node_id: string
  node_type: string
  level: 'info' | 'warning' | 'error'
  message: string
  data: Record<string, unknown>
  attempt: number
  created_at: string
}

export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired'

export interface ApprovalMini {
  id: string
  node_id: string
  title: string
  status: ApprovalStatus
  expires_at: string | null
  decided_by: UserMini | null
  decided_at: string | null
  note: string
}

export interface ExecutionDetail extends Execution {
  graph: Graph
  payload: Record<string, unknown>
  done: string[]
  logs: ExecutionLog[]
  approvals: ApprovalMini[]
}

export interface Approval extends ApprovalMini {
  execution: string
  message: string
  approver: 'approvers' | 'project_lead' | 'owners'
  approver_label: string
  workflow: { id: string; name: string }
  project: { id: string; name: string } | null
  created_at: string
  can_decide: boolean
}

export interface RecordOption {
  id: string
  label: string
}

export interface AppNotification {
  id: string
  /** workflow, approval, system, invoice, proposal, message, github and so on: the server adds kinds over time. */
  kind: string
  title: string
  body: string
  link: string
  is_read: boolean
  read_at: string | null
  created_at: string
}
