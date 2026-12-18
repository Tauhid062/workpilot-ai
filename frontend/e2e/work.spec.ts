import { expect, test, type Page } from '@playwright/test'

const DEMO_PASSWORD = 'WorkPilot!Demo1'

async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page).toHaveURL(/\/app$/)
}

test('the landing page links to sign-up', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: /get started/i }).first()).toHaveAttribute('href', '/register')
})

test('a project manager opens a project in every view and a task panel', async ({ page }) => {
  await signIn(page, 'pm.rahim@demo.workpilot.dev')
  await page.getByRole('link', { name: 'Projects' }).click()
  await page.getByRole('link', { name: /Greenleaf Storefront/ }).click()
  await expect(page.getByRole('heading', { name: /Greenleaf Storefront/ })).toBeVisible()
  for (const view of ['List', 'Timeline', 'Calendar', 'Milestones', 'Team', 'Activity', 'Board']) {
    await page.getByRole('tab', { name: view }).click()
    await expect(page).toHaveURL(new RegExp(`view=${view.toLowerCase()}`))
  }
  await page.getByRole('tab', { name: 'List' }).click()
  await page.getByRole('table').getByRole('button').first().click()
  await expect(page).toHaveURL(/task=/)
  await expect(page.getByRole('dialog')).toBeVisible()
})

test('a client lands on their portal and sees only their project', async ({ page }) => {
  await signIn(page, 'client.greenleaf@demo.workpilot.dev')
  await expect(page.getByText('Greenleaf Storefront').first()).toBeVisible()
  await expect(page.getByText('MediSync', { exact: false })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Clients' })).toHaveCount(0)
})
