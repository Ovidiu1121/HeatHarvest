import type { Page } from '@playwright/test'

export const APP_API_URL = 'http://127.0.0.1:8000'
export const TEST_API_URL = 'http://127.0.0.1:18040'

// Map and data tests exercise the real API. The hero has its own WebGL browser tests.
export async function omitIllustration(page: Page) {
    await page.route('**/visualization/index.html?embed=1', (route) => route.fulfill({ contentType: 'text/html', body: '<main></main>' }))
}

export const facilityMarker = (page: Page, id: string) => page.locator(`.facility-map-marker[data-facility-id="${id}"]`)
export const selectedMarker = (page: Page) => page.locator('.facility-marker-selected,.facility-marker-selected-associated')
export const consumerResult = (page: Page, id: string) => page.locator(`.result-row[data-result-id="${id}"]`)

export async function useTestBackend(page: Page) {
    await page.route(`${APP_API_URL}/**`, (route) =>
        route.continue({ url: route.request().url().replace(APP_API_URL, TEST_API_URL) }))
}
