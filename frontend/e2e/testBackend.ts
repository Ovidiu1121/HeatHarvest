import type { Page } from '@playwright/test'

export const APP_API_URL = 'http://127.0.0.1:8000'
export const TEST_API_URL = 'http://127.0.0.1:18040'

export async function useTestBackend(page: Page) {
    await page.route(`${APP_API_URL}/**`, (route) =>
        route.continue({ url: route.request().url().replace(APP_API_URL, TEST_API_URL) }))
}
