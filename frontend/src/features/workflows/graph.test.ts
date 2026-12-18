import { describe, expect, it } from 'vitest'
import type { Graph, NodeDef } from '@/types/workflows'
import { connectionProblem, needsApproval, newNode, newNodeId, removeNodes, signature, visibleFields } from './graph'

function def(over: Partial<NodeDef>): NodeDef {
  return {
    type: 'x', kind: 'action', label: 'X', description: '', icon: '', fields: [], outputs: ['next'], available: true,
    available_note: '', always_needs_approval: false, needs_approval_when: null, objects: [], field_paths: [], ...over,
  }
}

const trigger = def({ type: 'trigger.task_created', kind: 'trigger' })
const assign = def({
  type: 'action.assign_task',
  fields: [
    { name: 'mode', label: 'Assign to', type: 'select', required: true, default: 'project_lead', options: [] },
    { name: 'user', label: 'Person', type: 'user', required: true, show_if: { field: 'mode', equals: ['user'] } },
  ],
})
const email = def({ type: 'action.send_email', needs_approval_when: { field: 'to', equals: ['client'] } })
const defs = new Map([trigger, assign, email].map((d) => [d.type, d]))

const graph: Graph = {
  nodes: [
    { id: 'trigger', type: trigger.type, config: {}, position: { x: 0, y: 0 } },
    { id: 'a', type: assign.type, config: {}, position: { x: 0, y: 100 } },
    { id: 'b', type: email.type, config: {}, position: { x: 0, y: 200 } },
  ],
  edges: [
    { id: 'e1', source: 'trigger', target: 'a', sourceHandle: 'next' },
    { id: 'e2', source: 'a', target: 'b', sourceHandle: 'next' },
  ],
}

describe('workflow graph helpers', () => {
  it('shows a field only when its condition holds, using defaults', () => {
    expect(visibleFields(assign, {}).map((f) => f.name)).toEqual(['mode'])
    expect(visibleFields(assign, { mode: 'user' }).map((f) => f.name)).toEqual(['mode', 'user'])
  })

  it('knows which configured steps need an approval first', () => {
    expect(needsApproval(email, { to: 'team' })).toBe(false)
    expect(needsApproval(email, { to: 'client' })).toBe(true)
    expect(needsApproval(def({ always_needs_approval: true }), {})).toBe(true)
    expect(needsApproval(def({ kind: 'condition', always_needs_approval: true }), {})).toBe(false)
  })

  it('refuses loops, self links, links into the trigger and duplicates', () => {
    expect(connectionProblem(graph, defs, 'a', 'a', 'next')).toMatch(/itself/)
    expect(connectionProblem(graph, defs, 'b', 'trigger', 'next')).toMatch(/trigger/)
    expect(connectionProblem(graph, defs, 'a', 'b', 'next')).toMatch(/already/)
    expect(connectionProblem(graph, defs, 'b', 'a', 'next')).toMatch(/loop/)
    expect(connectionProblem(graph, defs, 'trigger', 'b', 'next')).toBeNull()
  })

  it('makes ids that are unique and match the server pattern', () => {
    expect(newNodeId('action.assign_task', ['assign_task-1'])).toBe('assign_task-2')
    expect(newNode(trigger, [], { x: 0, y: 0 }).id).toBe('trigger')
    expect(newNode(trigger, ['trigger'], { x: 0, y: 0 }).id).toBe('trigger-1')
    expect(newNode(assign, [], { x: 0, y: 0 }).config).toEqual({ mode: 'project_lead' })
    expect(newNodeId('weird type!', [])).toMatch(/^[A-Za-z0-9_-]{1,40}$/)
  })

  it('drops a removed step with its links, and signatures ignore order', () => {
    const left = removeNodes(graph, ['a'])
    expect(left.nodes.map((n) => n.id)).toEqual(['trigger', 'b'])
    expect(left.edges).toEqual([])
    const shuffled = { nodes: [...graph.nodes].reverse(), edges: [...graph.edges].reverse() }
    expect(signature(shuffled)).toBe(signature(graph))
  })
})
