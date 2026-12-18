import { expect, test } from '@playwright/test'

const DEMO_PASSWORD = 'WorkPilot!Demo1'

test('a new freelancer signs up, onboards and lands on the dashboard', async ({ page }) => {
  const email = `e2e.${Date.now()}@example.test`
  await page.goto('/register')
  await page.getByLabel('Full name').fill('Erin Tester')
  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill('a-long-e2e-password')
  await page.getByRole('button', { name: /create account/i }).click()

  await expect(page).toHaveURL(/\/onboarding/)
  await page.getByRole('button', { name: /freelancer/i }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Software development' }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Plan projects with AI' }).click()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Workspace name').fill('Erin Studio')
  await page.getByRole('button', { name: 'Create workspace' }).click()

  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { name: /erin/i })).toBeVisible()
  await expect(page.getByText('Erin Studio').first()).toBeVisible()
})

test('a client from the demo data cannot see the team page', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Work email').fill('client.greenleaf@demo.workpilot.dev')
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('link', { name: 'Team' })).toHaveCount(0)
})

test('the session survives a reload through the refresh cookie', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Work email').fill('owner@demo.workpilot.dev')
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page).toHaveURL(/\/app$/)
  await page.reload()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('link', { name: 'Team' })).toBeVisible()
})
