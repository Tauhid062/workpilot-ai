/**
 * Pure helpers between the stored workflow graph (JSON the backend validates and
 * runs) and the builder. Nothing here runs user input: a workflow is data.
 */
import type { ConfigValue, FieldSpec, Graph, GraphEdge, GraphNode, Issue, NodeDef, NodeKind } from '@/types/workflows'

export const KIND_LABEL: Record<NodeKind, string> = {
  trigger: 'Trigger',
  condition: 'Condition',
  control: 'Control',
  action: 'Action',
}

export const KIND_ORDER: NodeKind[] = ['trigger', 'condition', 'control', 'action']

export const HANDLE_LABEL: Record<string, string> = { next: '', true: 'Yes', false: 'No' }

export function defaults(def: NodeDef): Record<string, ConfigValue> {
  const out: Record<string, ConfigValue> = {}
  for (const f of def.fields) if (f.default !== undefined) out[f.name] = f.default
  return out
}

/** The config with defaults filled in, the way the engine reads it. */
export function effectiveConfig(def: NodeDef | undefined, config: Record<string, ConfigValue>) {
  return def ? { ...defaults(def), ...config } : { ...config }
}

function matches(rule: { field: string; equals: string[] }, cfg: Record<string, ConfigValue>) {
  return rule.equals.includes(String(cfg[rule.field] ?? ''))
}

/** Fields that apply with the current answers (e.g. "Person" only when "A specific person" is picked). */
export function visibleFields(def: NodeDef, config: Record<string, ConfigValue>): FieldSpec[] {
  const cfg = effectiveConfig(def, config)
  return def.fields.filter((f) => !f.show_if || matches(f.show_if, cfg))
}

/** Whether this step, as configured, must sit after a "Wait for approval" step. */
export function needsApproval(def: NodeDef | undefined, config: Record<string, ConfigValue>) {
  if (!def || def.kind !== 'action') return false
  if (def.always_needs_approval) return true
  return def.needs_approval_when ? matches(def.needs_approval_when, effectiveConfig(def, config)) : false
}

export function newNodeId(type: string, taken: Iterable<string>) {
  const used = new Set(taken)
  const stem = (type.split('.').pop() || 'step').replace(/[^A-Za-z0-9_-]/g, '').slice(0, 30) || 'step'
  let i = 1
  while (used.has(`${stem}-${i}`)) i += 1
  return `${stem}-${i}`
}

export function edgeId(source: string, handle: string, target: string) {
  return `${source}-${handle}-${target}`.slice(0, 80)
}

export function newNode(def: NodeDef, taken: Iterable<string>, position: { x: number; y: number }): GraphNode {
  const id = def.kind === 'trigger' ? uniqueTriggerId(taken) : newNodeId(def.type, taken)
  return { id, type: def.type, config: defaults(def), position }
}

function uniqueTriggerId(taken: Iterable<string>) {
  const used = new Set(taken)
  return used.has('trigger') ? newNodeId('trigger', used) : 'trigger'
}

/** Why a connection can't be made, or null when it can. Mirrors the backend's checks. */
export function connectionProblem(graph: Graph, defs: Map<string, NodeDef>, source: string, target: string, handle: string) {
  if (source === target) return "A step can't connect to itself."
  const dst = graph.nodes.find((n) => n.id === target)
  if (dst && defs.get(dst.type)?.kind === 'trigger') return 'Nothing can connect into the trigger.'
  if (graph.edges.some((e) => e.source === source && e.target === target && e.sourceHandle === handle)) return 'Those steps are already connected.'
  if (reaches(graph, target, source)) return 'That would make the steps loop back on themselves.'
  return null
}

function reaches(graph: Graph, from: string, to: string) {
  const seen = new Set<string>()
  const stack = [from]
  while (stack.length) {
    const id = stack.pop()!
    if (id === to) return true
    if (seen.has(id)) continue
    seen.add(id)
    for (const e of graph.edges) if (e.source === id) stack.push(e.target)
  }
  return false
}

export function connect(graph: Graph, source: string, target: string, handle: string): Graph {
  const edge: GraphEdge = { id: edgeId(source, handle, target), source, target, sourceHandle: handle }
  return { ...graph, edges: [...graph.edges, edge] }
}

export function removeNodes(graph: Graph, ids: string[]): Graph {
  const drop = new Set(ids)
  return {
    nodes: graph.nodes.filter((n) => !drop.has(n.id)),
    edges: graph.edges.filter((e) => !drop.has(e.source) && !drop.has(e.target)),
  }
}

export function issuesByNode(issues: Issue[]) {
  const map = new Map<string, Issue[]>()
  for (const i of issues) {
    if (!i.node_id) continue
    map.set(i.node_id, [...(map.get(i.node_id) ?? []), i])
  }
  return map
}

export function trigger(graph: Graph, defs: Map<string, NodeDef>) {
  return graph.nodes.find((n) => defs.get(n.type)?.kind === 'trigger')
}

/** Placeholders a templated field can use with this trigger: record fields and run variables. */
export function placeholders(triggerDef: NodeDef | undefined, runVariables: Record<string, string>) {
  return [
    ...(triggerDef?.field_paths ?? []).map((p) => ({ token: `{{${p}}}`, label: p })),
    ...Object.entries(runVariables).map(([k, label]) => ({ token: `{{${k}}}`, label })),
  ]
}

/** A stable string of the parts the server stores, to tell whether there are unsaved changes. */
export function signature(graph: Graph) {
  const nodes = [...graph.nodes]
    .sort((a, b) => a.id.localeCompare(b.id))
    .map((n) => [n.id, n.type, Object.entries(n.config).sort(([a], [b]) => a.localeCompare(b)), Math.round(n.position.x), Math.round(n.position.y)])
  const edges = [...graph.edges].map((e) => `${e.source}>${e.sourceHandle}>${e.target}`).sort()
  return JSON.stringify([nodes, edges])
}

export function emptyGraph(): Graph {
  return { nodes: [], edges: [] }
}
