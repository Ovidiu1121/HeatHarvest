import { expect, test } from '@playwright/test'
import { TEST_API_URL as API, facilityMarker, omitIllustration, useTestBackend } from './testBackend'

// The address keeps the page and the selected facility, so a refresh or a sent link opens the same view.
const EMPTY_TILE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)
type Facility = { facility_id: string, name: string }
let facilities: Facility[] = []

test.beforeAll(async ({ request }) => {
    facilities = (await (await request.get(`${API}/facilities`)).json()).facilities
})

test.beforeEach(async ({ page }) => {
    await omitIllustration(page)
    await useTestBackend(page)
    await page.route('https://*.tile.openstreetmap.org/**', (route) => route.fulfill({ contentType: 'image/png', body: EMPTY_TILE }))
})

const nav = (page: import('@playwright/test').Page, name: string) =>
    page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name })
const withQuery = (query: string) => (url: URL) => url.search === query
const analysisSelect = (page: import('@playwright/test').Page) => page.locator('.thermal-selector').getByLabel('Industrial facility')

test('the address follows the page and the facility, and survives a reload and the back button', async ({ page }) => {
    const facility = facilities[1]
    await page.goto('/')
    await facilityMarker(page, facility.facility_id).click()
    await expect(page).toHaveURL(withQuery(`?facility=${facility.facility_id}`))

    await nav(page, 'Opportunity Analysis').click()
    await expect(page).toHaveURL(withQuery(`?page=analysis&facility=${facility.facility_id}`))
    await expect(analysisSelect(page)).toHaveValue(facility.facility_id)

    await page.reload()
    await expect(page.getByRole('heading', { name: 'Opportunity Analysis' })).toBeVisible()
    await expect(analysisSelect(page)).toHaveValue(facility.facility_id)

    await page.goBack()
    await expect(page).toHaveURL(withQuery(`?facility=${facility.facility_id}`))
    await expect(nav(page, 'Explore')).toHaveAttribute('aria-current', 'page')
    await expect(page.locator('.plant-card')).toContainText(facility.name)
    await page.goForward()
    await expect(page.getByRole('heading', { name: 'Opportunity Analysis' })).toBeVisible()
})

test('a sent link opens the same page and facility', async ({ page }) => {
    const facility = facilities[2]
    await page.goto(`/?facility=${facility.facility_id}`)
    await expect(page.locator('.plant-card')).toContainText(facility.name)

    await page.goto('/?page=compare')
    await expect(page.getByRole('heading', { name: 'Compare & Audit' })).toBeVisible()
    await expect(nav(page, 'Compare & Audit')).toHaveAttribute('aria-current', 'page')
})

test('a link with an unknown page or facility opens the normal start page', async ({ page }) => {
    await page.goto('/?page=nope&facility=plo_999')
    await expect(nav(page, 'Explore')).toHaveAttribute('aria-current', 'page')
    await expect(page.locator('.plant-card')).toHaveCount(0)
    await expect(page.locator('.result-row').first()).toBeVisible()
    await expect(page.getByRole('alert')).toHaveCount(0)
    await expect(page).toHaveURL(withQuery(''))
})
