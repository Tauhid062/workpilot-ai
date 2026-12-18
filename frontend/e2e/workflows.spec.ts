import { expect, test, type Page } from '@playwright/test'

/**
 * Needs the seeded demo data and a Celery worker (or CELERY_TASK_ALWAYS_EAGER=1):
 * the "Client request to project" sample workflow runs in the background.
 */
const DEMO_PASSWORD = 'WorkPilot!Demo1'
const OWNER = 'owner@demo.workpilot.dev'
const CLIENT = 'client.greenleaf@demo.workpilot.dev'

async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page).toHaveURL(/\/app$/)
}

async function signOut(page: Page) {
  await page.context().clearCookies()
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear() })
}

test('an owner makes a workflow from a template, edits it and saves', async ({ page }) => {
  await signIn(page, OWNER)
  await page.getByRole('link', { name: 'Workflows' }).first().click()
  await page.getByRole('button', { name: 'Use template Urgent task alert' }).click()
  await expect(page).toHaveURL(/\/app\/workflows\/[0-9a-f-]{36}$/)
  const title = page.locator('#wf-title')
  await expect(title).toHaveValue(/Urgent task alert/)
  await title.fill('Urgent task alert (e2e)')
  await page.getByRole('button', { name: /^Save$/ }).click()
  await expect(page.getByText('Workflow saved')).toBeVisible()
  await page.getByRole('tab', { name: 'Runs' }).click()
  await page.getByRole('link', { name: 'Back to workflows' }).click()
  await expect(page.getByRole('link', { name: 'Urgent task alert (e2e)' })).toBeVisible()
})

test('a client request waits for an owner, who approves it', async ({ page }) => {
  const title = `E2E landing page ${Date.now()}`
  await signIn(page, CLIENT)
  await page.getByRole('button', { name: /New request/ }).click()
  await page.getByLabel('Title').fill(title)
  await page.getByLabel('Details').fill('A one-page site for the spring sale, with a sign-up form.')
  await page.getByRole('button', { name: /Send request/ }).click()
  await expect(page.getByText('Request sent to the team')).toBeVisible()
  await signOut(page)

  await signIn(page, OWNER)
  await page.goto('/app/workflows/approvals')
  const card = page.locator('article, [data-slot="card"]').filter({ hasText: title }).first()
  await expect(async () => {
    await page.reload()
    await expect(card).toBeVisible({ timeout: 2000 })
  }).toPass({ timeout: 30_000 })
  await card.getByLabel(/Note/).fill('Go ahead')
  await card.getByRole('button', { name: /Approve/ }).click()
  await expect(page.getByText('Approved. The workflow carries on.')).toBeVisible()
  await page.getByRole('tab', { name: 'Decided' }).click()
  await expect(page.getByText(title).first()).toBeVisible()
})
