import { expect, test } from '@playwright/test'
import { signIn } from './helpers.ts'

test('a project manager and the client talk in one conversation', async ({ browser }) => {
  const subject = `E2E question ${Date.now()}`

  const pm = await (await browser.newContext()).newPage()
  await signIn(pm, 'pm.rahim@demo.workpilot.dev')
  await pm.goto('/app/messages')
  await pm.getByRole('button', { name: 'New conversation' }).click()
  const dialog = pm.getByRole('dialog')
  await dialog.getByLabel('Project').selectOption({ label: 'Greenleaf Storefront' })
  await dialog.getByLabel('Subject').fill(subject)
  await dialog.getByLabel('Message').fill('Can we move the launch to Friday?')
  await dialog.getByRole('button', { name: 'Start conversation' }).click()
  await expect(pm.getByText('Can we move the launch to Friday?')).toBeVisible()

  const client = await (await browser.newContext()).newPage()
  await signIn(client, 'client.greenleaf@demo.workpilot.dev')
  await client.goto('/app/messages')
  await client.getByRole('link', { name: new RegExp(subject) }).click()
  await client.getByLabel('Message').fill('Friday works for us.')
  await client.getByRole('button', { name: /Send/ }).click()
  await expect(client.getByText('Friday works for us.')).toBeVisible()

  await pm.reload()
  await expect(pm.getByText('Friday works for us.')).toBeVisible()
})

test('another client cannot see the conversation list of Greenleaf', async ({ page }) => {
  await signIn(page, 'client.orbit@demo.workpilot.dev')
  await page.goto('/app/messages')
  await expect(page.getByText('Greenleaf Storefront')).toHaveCount(0)
})
