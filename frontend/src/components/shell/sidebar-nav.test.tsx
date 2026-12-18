import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderRoute } from '@/test/utils'
import { SidebarNav } from './sidebar-nav'

const state = vi.hoisted(() => ({ permissions: [] as string[], superAdmin: false }))

vi.mock('@/features/workspace/api', () => ({
  useActiveWorkspace: () => ({ workspace: { permissions: state.permissions }, workspaces: [] }),
}))
vi.mock('@/store/auth', () => ({
  useAuthStore: (sel: (s: unknown) => unknown) => sel({ user: { is_super_admin: state.superAdmin } }),
}))

describe('SidebarNav', () => {
  beforeEach(() => {
    state.permissions = []
    state.superAdmin = false
  })

  it('hides team from a client and shows messages when allowed', () => {
    state.permissions = ['projects.view', 'tasks.view', 'invoices.view', 'messages.use']
    renderRoute(<SidebarNav />, { path: '/app', initial: '/app' })
    expect(screen.queryByRole('link', { name: 'Team' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Dashboard' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Projects' })).toHaveAttribute('href', '/app/projects')
    expect(screen.getByRole('link', { name: 'Invoices' })).toHaveAttribute('href', '/app/invoices')
    expect(screen.queryByRole('link', { name: 'Bugs' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Messages' })).toHaveAttribute('href', '/app/messages')
    expect(screen.queryByRole('link', { name: 'Integrations' })).not.toBeInTheDocument()
    expect(screen.queryByText('Platform admin')).not.toBeInTheDocument()
  })

  it('shows team to members who can see it, and admin to super admins', () => {
    state.permissions = ['members.view']
    state.superAdmin = true
    renderRoute(<SidebarNav />, { path: '/app', initial: '/app' })
    expect(screen.getByRole('link', { name: 'Team' })).toHaveAttribute('href', '/app/team')
    expect(screen.getByRole('link', { name: 'Platform admin' })).toBeInTheDocument()
  })
})
