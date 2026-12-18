import type { ItemSectionKey } from '@/types/ai'

/** How each requirement section's items are shown and edited. */
export interface FieldDef {
  key: string
  label: string
  kind: 'text' | 'long' | 'number' | 'enum'
  options?: string[]
  unit?: string
}

const PRIORITY = ['low', 'medium', 'high', 'urgent']
const MOSCOW = ['must', 'should', 'could']
const LEVEL = ['low', 'medium', 'high']

export const SECTION_FIELDS: Record<Exclude<ItemSectionKey, 'missing_requirements' | 'client_questions'>, FieldDef[]> = {
  functional_requirements: [
    { key: 'title', label: 'Requirement', kind: 'text' },
    { key: 'description', label: 'Description', kind: 'long' },
    { key: 'priority', label: 'Priority', kind: 'enum', options: MOSCOW },
  ],
  non_functional_requirements: [
    { key: 'category', label: 'Category', kind: 'text' },
    { key: 'requirement', label: 'Requirement', kind: 'long' },
  ],
  tech_stack: [
    { key: 'layer', label: 'Layer', kind: 'text' },
    { key: 'choice', label: 'Choice', kind: 'text' },
    { key: 'reason', label: 'Why', kind: 'long' },
  ],
  modules: [
    { key: 'name', label: 'Module', kind: 'text' },
    { key: 'description', label: 'Description', kind: 'long' },
  ],
  phases: [
    { key: 'name', label: 'Phase', kind: 'text' },
    { key: 'goal', label: 'Goal', kind: 'long' },
    { key: 'duration_weeks_estimate', label: 'Duration', kind: 'number', unit: 'weeks' },
  ],
  tasks: [
    { key: 'title', label: 'Task', kind: 'text' },
    { key: 'module', label: 'Module', kind: 'text' },
    { key: 'phase', label: 'Phase', kind: 'text' },
    { key: 'estimate_hours', label: 'Estimate', kind: 'number', unit: 'h' },
    { key: 'priority', label: 'Priority', kind: 'enum', options: PRIORITY },
  ],
  milestones: [
    { key: 'title', label: 'Milestone', kind: 'text' },
    { key: 'description', label: 'Description', kind: 'long' },
    { key: 'phase', label: 'Phase', kind: 'text' },
  ],
  risks: [
    { key: 'risk', label: 'Risk', kind: 'long' },
    { key: 'impact', label: 'Impact', kind: 'enum', options: LEVEL },
    { key: 'mitigation', label: 'Mitigation', kind: 'long' },
  ],
}

export const STRING_SECTIONS: ItemSectionKey[] = ['missing_requirements', 'client_questions']

export function blankItem(fields: FieldDef[]): Record<string, unknown> {
  return Object.fromEntries(fields.map((f) => [f.key, f.kind === 'number' ? 0 : f.kind === 'enum' ? f.options![0] : '']))
}

/** The id the backend uses for an item's accept/reject decision: object items carry one, strings use their position. */
export function itemId(item: unknown, index: number): string {
  if (item && typeof item === 'object' && 'id' in item) return String((item as { id: string }).id)
  return String(index)
}

/** Items that would be kept when the analysis becomes a project. */
export function keptCount(items: unknown[], decisions: Record<string, string> | undefined) {
  return items.filter((it, i) => decisions?.[itemId(it, i)] !== 'rejected').length
}
