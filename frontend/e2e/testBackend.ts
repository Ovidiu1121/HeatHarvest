import type { Page } from '@playwright/test'

export const APP_API_URL = 'http://127.0.0.1:8000'
export const TEST_API_URL = 'http://127.0.0.1:18040'

// The Explore page opens with the 3D demonstration. Tests that are not about it start with it collapsed
// (the same saved choice as its "Collapse visualization" button), so the WebGL scene does not slow them down.
export async function collapseHeroVisualization(page: Page) {
    await page.addInitScript(() => localStorage.setItem('heatharvest.visualization.collapsed', 'true'))
}

export async function useTestBackend(page: Page) {
    await page.route(`${APP_API_URL}/**`, (route) =>
        route.continue({ url: route.request().url().replace(APP_API_URL, TEST_API_URL) }))
}
