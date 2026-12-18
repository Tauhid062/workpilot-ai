import { expect, test } from '@playwright/test'
import { signIn } from './helpers.ts'

test('the owner sees each integration and an honest setup state', async ({ page }) => {
  await signIn(page, 'owner@demo.workpilot.dev')
  await page.goto('/app/integrations')
  await expect(page.getByRole('heading', { name: 'Integrations' })).toBeVisible()
  // Without GitHub keys on the server the page explains the setup instead of faking a connection.
  const notSetUp = page.getByText("GitHub isn't set up on this server yet.")
  const connect = page.getByRole('button', { name: 'Connect GitHub' })
  await expect(notSetUp.or(connect)).toBeVisible()
  await expect(page.getByText(/Calendar feed/i).first()).toBeVisible()
})

test('a developer cannot open integrations', async ({ page }) => {
  await signIn(page, 'dev.nadia@demo.workpilot.dev')
  await expect(page.getByRole('link', { name: 'Integrations' })).toHaveCount(0)
})
