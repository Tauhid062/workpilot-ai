import { expect, test } from '@playwright/test'
import { signIn } from './helpers.ts'

// Runs with PAYMENTS_MODE=simulated (the development default). No card is charged.

test('the owner sees invoices in test mode and opens one', async ({ page }) => {
  await signIn(page, 'owner@demo.workpilot.dev')
  await page.goto('/app/invoices')
  await expect(page.getByRole('heading', { name: 'Invoices' })).toBeVisible()
  const first = page.getByRole('table').getByRole('link').first()
  const number = (await first.textContent())?.trim() ?? ''
  await first.click()
  await expect(page.getByRole('heading', { name: `Invoice ${number}` })).toBeVisible()
  await expect(page.getByRole('button', { name: /PDF/ })).toBeVisible()
})

test('the owner saves a draft invoice', async ({ page }) => {
  await signIn(page, 'owner@demo.workpilot.dev')
  await page.goto('/app/invoices')
  await page.getByRole('button', { name: 'New invoice' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Client').selectOption({ index: 1 })
  await dialog.getByLabel('Item 1 description').fill('E2E design review')
  await dialog.getByLabel('Item 1 unit price').fill('250')
  await dialog.getByRole('button', { name: 'Save draft' }).click()
  await expect(page.getByRole('heading', { name: /^Invoice / })).toBeVisible()
  await expect(page.getByText('E2E design review')).toBeVisible()
})

test('a client sees only their own invoices', async ({ page }) => {
  await signIn(page, 'client.greenleaf@demo.workpilot.dev')
  await page.goto('/app/invoices')
  await expect(page.getByRole('heading', { name: 'Invoices' })).toBeVisible()
  await expect(page.getByText('MediSync')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'New invoice' })).toHaveCount(0)
})
