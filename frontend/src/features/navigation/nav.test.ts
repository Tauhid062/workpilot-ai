import { describe, expect, it } from 'vitest'
import { visibleNav } from './nav'

const labels = (perms: string[]) => visibleNav(perms).flatMap((s) => s.items.map((i) => i.label))

describe('role-aware navigation', () => {
  it('shows a client only what they can see', () => {
    const client = labels(['projects.view', 'tasks.view', 'invoices.view', 'proposals.view', 'requests.submit'])
    expect(client).toContain('Projects')
    expect(client).toContain('Invoices')
    expect(client).not.toContain('Team')
    expect(client).not.toContain('Billing')
    expect(client).not.toContain('Workflows')
  })

  it('shows team and billing to an owner-level member', () => {
    const owner = labels(['projects.view', 'tasks.view', 'members.view', 'billing.manage', 'workflows.view', 'clients.view'])
    expect(owner).toEqual(expect.arrayContaining(['Dashboard', 'Team', 'Billing', 'Workflows', 'Clients', 'Settings']))
  })

  it('drops sections with nothing visible', () => {
    const sections = visibleNav([]).map((s) => s.label)
    expect(sections).not.toContain('Operations')
    expect(labels([])).toEqual(['Dashboard', 'Settings'])
  })

  it('gives clients the analyzer only, and keeps the planner for people who can create projects', () => {
    const client = labels(['projects.view', 'ai.requirements', 'requests.submit'])
    expect(client).toContain('Requirements')
    expect(client).not.toContain('Assistant')
    expect(client).not.toContain('Drafts')
    expect(client).not.toContain('Planner')

    const developer = labels(['projects.view', 'tasks.view', 'ai.use'])
    expect(developer).toEqual(expect.arrayContaining(['Assistant', 'Drafts']))
    expect(developer).not.toContain('Planner')
    expect(developer).not.toContain('AI usage')

    const manager = labels(['projects.view', 'projects.create', 'ai.use', 'ai.requirements'])
    expect(manager).toEqual(expect.arrayContaining(['Assistant', 'Requirements', 'Planner', 'Drafts']))
  })
})
