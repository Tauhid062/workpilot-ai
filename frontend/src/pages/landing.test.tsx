import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { useAuthStore } from '@/store/auth'
import { renderRoute } from '@/test/utils'
import { LandingPage } from './landing'

describe('LandingPage', () => {
  beforeEach(() => useAuthStore.setState({ access: null, user: null, status: 'anonymous' }))

  it('invites visitors to sign up and lists only modules that are built', () => {
    renderRoute(<LandingPage />)
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /get started|create a free workspace/i }).length).toBeGreaterThan(0)
    expect(screen.queryByText('Coming soon')).not.toBeInTheDocument()
    expect(screen.getByText('Proposals and invoices')).toBeInTheDocument()
  })

  it('sends signed-in people to the app', () => {
    useAuthStore.setState({ status: 'authenticated' })
    renderRoute(<LandingPage />)
    expect(screen.getAllByRole('link', { name: /open the app/i })[0]).toHaveAttribute('href', '/app')
  })
})
