import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAuthStore } from '@/store/auth'
import { jsonResponse, renderRoute } from '@/test/utils'
import { LoginPage } from './login'

const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ access: null, user: null, status: 'anonymous' })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('LoginPage', () => {
  it('validates before calling the API', async () => {
    renderRoute(<LoginPage />, { path: '/login', initial: '/login' })
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows the server error when sign-in fails', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error: { code: 'invalid_credentials', message: 'Email or password is incorrect.' } }, 401),
    )
    renderRoute(<LoginPage />, { path: '/login', initial: '/login' })
    await userEvent.type(screen.getByLabelText('Work email'), 'amelia@demo.workpilot.dev')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Email or password is incorrect.')).toBeInTheDocument()
    expect(useAuthStore.getState().status).toBe('anonymous')
  })

  it('stores the session and leaves the page on success', async () => {
    const user = { id: 'u1', email: 'amelia@demo.workpilot.dev', full_name: 'Amelia Hart', is_onboarded: true }
    fetchMock.mockResolvedValueOnce(jsonResponse({ access: 'tok', user }))
    const { router } = renderRoute(<LoginPage />, { path: '/login', initial: '/login' })
    await userEvent.type(screen.getByLabelText('Work email'), user.email)
    await userEvent.type(screen.getByLabelText('Password'), 'WorkPilot!Demo1')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/app'))
    expect(useAuthStore.getState().access).toBe('tok')
  })
})
