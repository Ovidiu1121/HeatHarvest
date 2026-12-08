import { consumerDisplayName } from '../src/consumerMatching'
import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { TEST_API_URL as API, facilityMarker, selectedMarker, consumerResult, useTestBackend, omitIllustration } from './testBackend'

// RH-51: the Explore workspace. Map and panel share one height, the map never moves on selection,
// and the panel navigates between results and details with back buttons.
const EMPTY_TILE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)
const FACILITY = 'plo_002'

let browserErrors: string[] = []

test.beforeEach(async ({ page }) => {
    await omitIllustration(page)
    browserErrors = []
    page.on('pageerror', (error) => browserErrors.push(error.message))
    page.on('console', (message) => {
        if (message.type() === 'error') browserErrors.push(message.text())
    })
    await useTestBackend(page)
    await page.route('https://*.tile.openstreetmap.org/**', (route) => route.fulfill({ contentType: 'image/png', body: EMPTY_TILE }))
    await page.setViewportSize({ width: 1440, height: 900 })
})

test.afterEach(() => {
    expect(browserErrors, 'errors in the browser console').toEqual([])
})

async function facilityName(request: APIRequestContext, id = FACILITY): Promise<string> {
    return (await (await request.get(`${API}/facilities/${id}`)).json()).name
}

async function openExplore(page: Page) {
    await page.goto('/')
    await expect(page.locator('.facility-map-marker').first()).toBeVisible()
    await expect(page.locator('.development-site').first()).toBeAttached()
}

const panel = (page: Page) => page.locator('.explore-panel')
const map = (page: Page) => page.locator('.facility-map')

async function box(page: Page, selector: string) {
    return page.locator(selector).first().evaluate((element) => {
        const rect = element.getBoundingClientRect()
        return { x: rect.x + scrollX, y: rect.y + scrollY, width: rect.width, height: rect.height }
    })
}

// Marker centres relative to the map: they only change if the map moves or zooms.
async function markerOffsets(page: Page) {
    return map(page).evaluate((element) => {
        const area = element.getBoundingClientRect()
        return Array.from(element.querySelectorAll('.facility-map-marker')).slice(0, 2).map((marker) => {
            const rect = marker.getBoundingClientRect()
            return [Math.round(rect.x + rect.width / 2 - area.x), Math.round(rect.y + rect.height / 2 - area.y)]
        })
    })
}

async function clickFirstSite(page: Page) {
    await page.locator('.development-site').first().dispatchEvent('click')
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
}

function expectClose(actual: number, expected: number) {
    expect(Math.abs(actual - expected)).toBeLessThanOrEqual(1)
}

test('panel and map share one height and only the panel body scrolls', async ({ page, request }) => {
    await openExplore(page)
    const workspace = await box(page, '.explore-workspace')

    // The panel never grows the page: it keeps the map's height and the workspace keeps its size.
    const check = async () => {
        expectClose((await box(page, '.explore-panel')).height, (await box(page, '.facility-map')).height)
        expectClose((await box(page, '.explore-workspace')).height, workspace.height)
        const body = page.locator('.panel-body')
        expect(await body.evaluate((element) => getComputedStyle(element).overflowY)).toBe('auto')
    }
    await check()
    await facilityMarker(page, FACILITY).press('Enter')
    await expect(page.getByRole('region', { name: `Facility profile for ${await facilityName(request)}` })).toBeVisible()
    await check()
    await clickFirstSite(page)
    await check()
})

test('selecting and closing never moves or resizes the map', async ({ page }) => {
    await openExplore(page)
    const mapBox = await box(page, '.facility-map')
    const markers = await markerOffsets(page)
    const unchanged = async () => {
        expect(await box(page, '.facility-map')).toEqual(mapBox)
        expect(await markerOffsets(page)).toEqual(markers)
    }

    await facilityMarker(page, FACILITY).press('Enter')
    await unchanged()
    await clickFirstSite(page)
    await unchanged()
    await page.getByRole('button', { name: 'Close development site details' }).click()
    await unchanged()
    await page.getByRole('button', { name: 'Clear selected facility' }).click()
    await expect(selectedMarker(page)).toHaveCount(0)
    await unchanged()
})

test('the legend sits on the map and messages sit in one line under the controls', async ({ page }) => {
    await openExplore(page)
    await expect(page.locator('.explore-workspace').getByLabel('Map legend')).toBeVisible()
    await page.getByRole('button', { name: /^Site filters/ }).click()
    await page.getByLabel('Development site screening').selectOption('review')
    await page.getByLabel('Minimum area (ha)').fill('99999')
    await expect(page.locator('.explore-status').getByText('No published development sites match these filters.')).toBeVisible()
})

test('back from a site returns to plant details when they were open, otherwise to results', async ({ page, request }) => {
    const name = await facilityName(request)
    await openExplore(page)
    await facilityMarker(page, FACILITY).press('Enter')
    const card = page.getByRole('region', { name: `Facility profile for ${name}` })
    await card.getByRole('button', { name: 'Details' }).click()
    const details = page.getByRole('region', { name: `Facility details for ${name}` })
    await expect(details).toBeVisible()

    await clickFirstSite(page)
    await expect(details).toHaveCount(0)
    await page.getByRole('button', { name: 'Close development site details' }).click()
    await expect(details).toBeVisible()

    await page.getByRole('button', { name: 'Back to results' }).click()
    await expect(card).toBeVisible()
    await expect(card.getByRole('button', { name: 'Details' })).toBeFocused()

    await clickFirstSite(page)
    await page.getByRole('button', { name: 'Close development site details' }).click()
    await expect(card).toBeVisible()
})

test('a pinned consumer hidden by filters keeps its details', async ({ page, request }) => {
    const inventory = await (await request.get(`${API}/consumers`)).json()
    const consumer = inventory.consumers[0]
    await openExplore(page)
    await page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name: 'Existing Consumers', exact: true }).click()
    await consumerResult(page, consumer.consumer_id).click()
    const details = panel(page).getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })
    await expect(details).toBeVisible()

    await page.getByRole('button', { name: /^Consumer filters/ }).click()
    const category = consumer.category.replaceAll('_', ' ')
    await page.getByRole('region', { name: 'Consumer filters' })
        .getByRole('button', { name: new RegExp(`^${category}`, 'i') }).click()
    await page.keyboard.press('Escape')
    await expect(details).toBeVisible()

    await page.getByRole('button', { name: 'Close consumer details' }).click()
    await expect(details).toHaveCount(0)
})

const siteList = (page: Page) => panel(page).getByRole('list', { name: 'Development sites' })

test('the find box filters the panel lists without touching the map', async ({ page }) => {
    await openExplore(page)
    await expect(panel(page).getByRole('searchbox')).toHaveCount(0)
    await page.getByRole('button', { name: 'Both', exact: true }).click()
    const rows = panel(page).getByRole('list', { name: 'Consumers' }).getByRole('button')
    await expect(rows.first()).toBeVisible()
    const total = await rows.count()
    expect(total).toBeGreaterThan(1)
    const sitesOnMap = await page.locator('.development-site').count()
    const find = panel(page).getByLabel('Find by name')

    await find.fill('no-such-pilot-consumer')
    await expect(panel(page).getByText('No matches for this name.')).toBeVisible()
    await expect(rows).toHaveCount(0)
    await find.fill('zzz')
    await expect(rows).toHaveCount(0)
    await expect(page.locator('.development-site')).toHaveCount(sitesOnMap)

    await find.fill('')
    await expect(rows).toHaveCount(total)
})

test('hovering a list row highlights it on the map', async ({ page }) => {
    await openExplore(page)
    // The highlight is a 4 px outline (selected shapes use 3 px).
    const highlighted = page.locator('.development-site[stroke-width="4"]')
    await expect(highlighted).toHaveCount(0)
    await siteList(page).getByRole('button').first().hover()
    await expect(highlighted).toHaveCount(1)
    await page.locator('.facility-map').hover({ position: { x: 20, y: 200 } })
    await expect(highlighted).toHaveCount(0)
})

test('selecting a row opens its details and back returns focus to that row', async ({ page }) => {
    await openExplore(page)
    const row = siteList(page).getByRole('button').nth(1)
    await row.focus()
    await page.keyboard.press('Enter')
    const back = page.getByRole('button', { name: 'Close development site details' })
    await expect(back).toBeFocused()
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('region', { name: /^Development site / })).toHaveCount(0)
    await expect(siteList(page).getByRole('button').nth(1)).toBeFocused()
})

test('facility details open the Report tab', async ({ page, request }) => {
    const name = await facilityName(request)
    await openExplore(page)
    await facilityMarker(page, FACILITY).press('Enter')
    await page.getByRole('region', { name: `Facility profile for ${name}` }).getByRole('button', { name: 'Details' }).click()
    await page.getByRole('tab', { name: 'Report' }).click()
    const details = page.getByRole('region', { name: `Facility details for ${name}` })
    await expect(details.getByRole('tab', { name: 'Report' })).toHaveAttribute('aria-selected', 'true')
    await expect(details.getByRole('button', { name: 'Download report (PDF)' })).toBeVisible()

    // Tabs work with the keyboard, and the chosen tab is kept for the next plant.
    await details.getByRole('tab', { name: 'Report' }).focus()
    await page.keyboard.press('Home')
    await expect(details.getByRole('tab', { name: 'Overview' })).toBeFocused()
    await expect(details.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
    await page.keyboard.press('ArrowRight')
    await expect(details.getByRole('tab', { name: 'Evidence' })).toHaveAttribute('aria-selected', 'true')
    await expect(details).toContainText('Reported energy information')
})

for (const width of [390, 1440]) {
    test(`filters open over a stationary map at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 844 })
        await openExplore(page)
        await page.getByRole('button', { name: 'Both', exact: true }).click()
        const site = page.getByRole('button', { name: /^Site filters/ })
        const consumer = page.getByRole('button', { name: /^Consumer filters/ })
        const screening = page.getByLabel('Development site screening')
        await expect(consumer).toBeVisible()
        await expect(screening).toHaveCount(0)
        await page.evaluate(() => document.fonts.ready)
        const bounds = await box(page, '.facility-map')
        const markers = await markerOffsets(page)
        const expectMapStable = async () => {
            expect(await box(page, '.facility-map')).toEqual(bounds)
            expect(await markerOffsets(page)).toEqual(markers)
        }
        const expectOverlay = async () => {
            await expectMapStable()
            const menu = await box(page, '.filter-popover:not([hidden])')
            // The whole panel stays over the map, leaving the adjacent detail controls clickable.
            expect(menu.x).toBeGreaterThanOrEqual(bounds.x - 1)
            expect(menu.x + menu.width).toBeLessThanOrEqual(bounds.x + bounds.width + 1)
            expect(menu.y + menu.height).toBeGreaterThan(bounds.y)
            expect(menu.y + menu.height).toBeLessThanOrEqual(bounds.y + bounds.height + 1)
            expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        }

        await site.press('Enter')
        await page.keyboard.press('Tab')
        await expect(screening).toBeFocused()
        await screening.selectOption('both')
        await page.getByLabel('Minimum area (ha)').fill('5')
        await expectOverlay()
        await page.keyboard.press('Escape')
        await expect(screening).toHaveCount(0)
        await expect(site).toBeFocused()
        await expect(site).toContainText('2')
        await expectMapStable()

        await consumer.click()
        await expect(page.getByRole('region', { name: 'Consumer filters' })).toBeVisible()
        await expectOverlay()
        await page.getByRole('heading', { name: 'Opportunity map' }).click()
        await expect(consumer).toHaveAttribute('aria-expanded', 'false')
        await page.getByRole('button', { name: 'Reset', exact: true }).click()
        await expect(site).not.toContainText('2')
        await expectMapStable()
    })
}

test('panel views animate in the direction of navigation', async ({ page }) => {
    await openExplore(page)
    await clickFirstSite(page)
    await expect(page.locator('.panel-view')).toHaveClass(/panel-enter-forward/)
    await page.getByRole('button', { name: 'Close development site details' }).click()
    await expect(page.locator('.panel-view')).toHaveClass(/panel-enter-back/)
})

test('the message line animates in', async ({ page }) => {
    await openExplore(page)
    await page.getByRole('button', { name: 'Search from map point' }).click()
    const status = page.locator('.explore-status')
    await expect(status).toBeVisible()
    expect(await status.evaluate((element) => getComputedStyle(element).animationName)).not.toBe('none')
})

test('narrow screens stack the map above the panel', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await openExplore(page)
    const mapBox = await box(page, '.facility-map')
    const panelBox = await box(page, '.explore-panel')
    expect(mapBox.height).toBeLessThanOrEqual(520)
    expect(panelBox.y).toBeGreaterThanOrEqual(mapBox.y + mapBox.height - 1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)

    await page.locator('.development-site').first().dispatchEvent('click')
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
    expect(await box(page, '.facility-map')).toEqual(mapBox)
    await page.getByRole('button', { name: 'Automated screening' }).click()
    await expect(page.getByRole('button', { name: 'Visual verification' })).toHaveCount(0)
    const body = page.locator('.panel-body')
    expect(await body.evaluate((element) => element.scrollHeight > element.clientHeight)).toBe(true)
})

test.describe('with reduced motion', () => {
    test.use({ reducedMotion: 'reduce' })

    test('animations are switched off', async ({ page }) => {
        await openExplore(page)
        await clickFirstSite(page)
        const duration = await page.locator('.panel-view').evaluate((element) => parseFloat(getComputedStyle(element).animationDuration))
        expect(duration).toBeLessThanOrEqual(0.001)
    })
})

test('the hover highlight does not stick after choosing a row', async ({ page }) => {
    await openExplore(page)
    const row = siteList(page).getByRole('button').first()
    await row.hover()
    await expect(page.locator('.development-site[stroke-width="4"]')).toHaveCount(1)
    await row.click()
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
    await expect(page.locator('.development-site[stroke-width="4"]')).toHaveCount(0)
})


test.describe('small touch map', () => {
    test.use({ hasTouch: true })

    test('each pilot facility has a separate tappable marker at 320px', async ({ page }) => {
        await page.setViewportSize({ width: 320, height: 740 })
        await openExplore(page)
        const markers = page.locator('.facility-map-marker')
        const ids = await markers.evaluateAll((items) => items.map((item) => item.getAttribute('data-facility-id')!))
        expect(ids.length).toBeGreaterThan(1)
        for (const id of ids) {
            await facilityMarker(page, id).tap()
            await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', id)
            await page.locator('.plant-card-clear').tap()
        }
    })
})
