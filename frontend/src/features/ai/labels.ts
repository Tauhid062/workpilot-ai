import type { DraftKind, DraftTone, ItemSectionKey, SectionKey } from '@/types/ai'

export const SECTION_LABELS: Record<SectionKey, string> = {
  overview: 'Project overview',
  functional_requirements: 'Functional requirements',
  non_functional_requirements: 'Non-functional requirements',
  tech_stack: 'Suggested technology stack',
  modules: 'Major modules',
  phases: 'Development phases',
  tasks: 'Task breakdown',
  milestones: 'Milestones',
  risks: 'Risk analysis',
  missing_requirements: 'Missing requirements',
  client_questions: 'Questions for the client',
}
export const SECTION_ORDER = Object.keys(SECTION_LABELS) as SectionKey[]
export const ITEM_SECTIONS = SECTION_ORDER.filter((s) => s !== 'overview') as ItemSectionKey[]

export const DRAFT_KINDS: { value: DraftKind; label: string; hint: string }[] = [
  { value: 'email', label: 'Email', hint: 'A message to a client or teammate' },
  { value: 'client_update', label: 'Client update', hint: 'Where the project stands, from its real numbers' },
  { value: 'progress_summary', label: 'Progress summary', hint: 'What got done and what is next' },
  { value: 'meeting_agenda', label: 'Meeting agenda', hint: 'Topics and time slots' },
  { value: 'meeting_notes', label: 'Meeting notes summary', hint: 'Paste raw notes, get decisions and actions' },
  { value: 'follow_up', label: 'Follow-up', hint: 'A polite nudge after a meeting or a quiet thread' },
  { value: 'rewrite', label: 'Rewrite a message', hint: 'Paste a message and change its tone' },
]
export const DRAFT_KIND_LABEL = Object.fromEntries(DRAFT_KINDS.map((k) => [k.value, k.label])) as Record<DraftKind, string>

export const TONES: { value: DraftTone; label: string }[] = [
  { value: 'professional', label: 'Professional' },
  { value: 'friendly', label: 'Friendly' },
  { value: 'formal', label: 'Formal' },
  { value: 'concise', label: 'Concise' },
]

export const FEATURE_LABELS: Record<string, string> = {
  requirements: 'Requirement analyzer',
  planner: 'Project planner',
  communication: 'Communication drafts',
  assistant: 'Business assistant',
}

/** A short, honest label for where a result came from. */
export function engineLabel(meta: { is_demo: boolean; model_name: string }) {
  return meta.is_demo ? 'Demo mode' : meta.model_name || 'AI'
}

export const SUGGESTED_PROMPTS = [
  'Which projects are overdue?',
  'What tasks are assigned to me?',
  'Who has the highest workload?',
  'Summarize this week’s progress',
  'Which invoices are unpaid?',
]
