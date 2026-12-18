import { expect, type Page } from '@playwright/test'

export const DEMO_PASSWORD = 'WorkPilot!Demo1'

export async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(DEMO_PASSWORD)
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page).toHaveURL(/\/app$/)
}
