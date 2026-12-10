import { screeningNote } from '../src/screeningCopy'
import { sharedGapNote } from '../src/comparison'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { APP_API_URL, TEST_API_URL as API, selectedMarker, useTestBackend, omitIllustration, mockBasemapTiles } from './testBackend'

// RH-46: every value on the page must come from the running backend (GET /comparison and the existing endpoints).
type Row = {
    facility_id: string
    name: string
    industrial_sector: string | null
    ranking: { opportunity_score: number | null }
    consumer_inventory_status: string
    consumers: { total: number, nearest_distance_km: number | null, verified: number }
    development_sites: { availability: string, priority: number | null, review: number | null }
    thermal: { published: boolean, valid_observations: number, data_confidence: string }
    public_industrial_data: { reported_electricity_mwh_per_year: number | null, reported_heat_mwh_per_year: number | null }
    data_gaps: string[]
}
type Comparison = { consumer_radius_km: number, facilities: Row[], notes: string[] }

// Same formatting as src/comparison.ts.
const formatPriority = (score: number | null) =>
    score === null ? 'Not available' : `${score.toLocaleString('en', { maximumFractionDigits: 1 })} / 100`
const formatKm = (distance: number | null) =>
    distance === null ? 'Not available' : `${distance.toLocaleString('en', { maximumFractionDigits: 2 })} km`

let comparison: Comparison
let browserErrors: string[] = []

test.beforeEach(async ({ page, request }) => {
    await omitIllustration(page)
    browserErrors = []
    page.on('pageerror', (error) => browserErrors.push(error.message))
    page.on('console', (message) => {
        if (message.type() === 'error') browserErrors.push(message.text())
    })
    await useTestBackend(page)
    await mockBasemapTiles(page)
    const response = await request.get(`${API}/comparison`)
    expect(response.ok()).toBe(true)
    comparison = await response.json() as Comparison
    expect(comparison.facilities.length).toBeGreaterThan(1)
})

test.afterEach(() => {
    expect(browserErrors, 'errors in the browser console').toEqual([])
})

async function openCompare(page: Page) {
    await page.goto('/')
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Compare & Audit' }).click()
    const table = page.getByRole('region', { name: 'Facility comparison table' })
    await expect(table).toBeVisible()
    return table
}

const rowOf = (page: Page, name: string) =>
    page.getByRole('region', { name: 'Facility comparison table' }).getByRole('row').filter({ has: page.getByRole('button', { name, exact: true }) })

test('compares every pilot facility with the values from the backend', async ({ page, request }) => {
    const table = await openCompare(page)
    await expect(table.getByRole('columnheader')).toHaveText([
        'Facility', 'Geographic priority', 'Nearest consumer', `Consumers within ${comparison.consumer_radius_km} km`,
        'Development sites', 'Satellite evidence', 'Reported energy', 'Data gaps',
    ])
    await expect(table.locator('tbody tr')).toHaveCount(comparison.facilities.length)
    // Highest geographic priority first.
    const ranked = [...comparison.facilities].sort((a, b) => (b.ranking.opportunity_score ?? -Infinity) - (a.ranking.opportunity_score ?? -Infinity))
    await expect(table.locator('tbody th button')).toHaveText(ranked.map((row) => row.name))

    for (const row of comparison.facilities) {
        // The comparison repeats the published matching; it does not compute its own ranking.
        const facility = await (await request.get(`${API}/facilities/${row.facility_id}`)).json()
        expect(row.ranking).toEqual(facility.ranking)
        expect(row.consumers.total).toBe(facility.nearby_consumers.length)

        const cells = rowOf(page, row.name).getByRole('cell')
        await expect(cells.nth(0)).toHaveText(formatPriority(row.ranking.opportunity_score))
        await expect(cells.nth(1)).toHaveText(formatKm(row.consumers.nearest_distance_km))
        if (row.consumer_inventory_status === 'unavailable') {
            await expect(cells.nth(2)).toHaveText('Inventory unavailable')
        } else {
            await expect(cells.nth(2)).toContainText(`${row.consumers.total} (${row.consumers.verified} verified)`)
            if (row.consumer_inventory_status === 'incomplete') await expect(cells.nth(2)).toContainText('Partial inventory')
        }
        if (row.development_sites.availability !== 'unavailable') {
            await expect(cells.nth(3)).toContainText(`${row.development_sites.priority} priority · ${row.development_sites.review} to review`)
        } else {
            await expect(cells.nth(3)).toHaveText('Not available')
        }
        await expect(cells.nth(4)).toContainText(row.thermal.published
            ? `${row.thermal.valid_observations.toLocaleString('en')} observations` : 'No published observations')
        const energy = row.public_industrial_data
        await expect(cells.nth(5)).toContainText(energy.reported_electricity_mwh_per_year === null ? 'Electricity: Not reported' : 'Electricity: ')
        await expect(cells.nth(5)).toContainText(energy.reported_heat_mwh_per_year === null ? 'Heat: Not reported' : 'Heat: ')
        await expect(cells.nth(6)).toHaveText(row.data_gaps.length === 0 ? 'None'
            : `${row.data_gaps.length} gap${row.data_gaps.length === 1 ? '' : 's'}`)
    }

    const notes = page.getByText('How to read this comparison')
    await notes.click()
    await expect(page.locator('.compare-notes')).toContainText('nearest identified consumer')
})

test('lists the data gaps: shared ones once, the rest per facility', async ({ page }) => {
    await openCompare(page)
    const [first, ...others] = comparison.facilities
    const shared = first.data_gaps.filter((gap) => others.every((row) => row.data_gaps.includes(gap)))
    const sharedBox = page.getByRole('note', { name: 'Gaps for all facilities' })
    if (shared.length > 0) {
        await expect(sharedBox.getByRole('listitem')).toHaveText(shared.map((gap) => sharedGapNote(screeningNote(gap))))
        await expect(sharedBox).not.toContainText('this facility')
    } else await expect(sharedBox).toHaveCount(0)

    for (const row of comparison.facilities) {
        const card = page.getByRole('article', { name: `Sources and data gaps for ${row.name}` })
        await card.locator('summary').click()
        const own = row.data_gaps.filter((gap) => !shared.includes(gap))
        if (own.length > 0) await expect(card.getByRole('listitem')).toHaveText(own.map(screeningNote))
        else await expect(card).toContainText('No further gaps for this facility.')
        await expect(card).toContainText('Landsat')
    }

    // The gap count in the table jumps to the facility's card.
    const target = comparison.facilities.at(-1)!
    const targetCard = page.getByRole('article', { name: `Sources and data gaps for ${target.name}` })
    await targetCard.locator('summary').click()
    await expect(targetCard.locator('dl')).toBeHidden()
    await rowOf(page, target.name).getByRole('link').click()
    await expect(targetCard.locator('dl')).toBeVisible()
    await expect(page).toHaveURL(new RegExp(`#audit-${target.facility_id}$`))
    await expect(page.getByRole('article', { name: `Sources and data gaps for ${target.name}` })).toBeInViewport()
    await expect(page.getByRole('heading', { name: 'Compare & Audit' })).toBeVisible()
})

test('opens a facility on the map from its name or its row', async ({ page }) => {
    const [first, second] = comparison.facilities
    await openCompare(page)
    await page.getByRole('button', { name: first.name, exact: true }).click()

    const nav = page.getByRole('navigation', { name: 'Main navigation' })
    await expect(nav.getByRole('button', { name: 'Explore' })).toHaveAttribute('aria-current', 'page')
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', first.facility_id)
    // The map is centred on the facility: its marker sits in the middle of the map.
    const facilityIndex = comparison.facilities.findIndex((facility) => facility.facility_id === first.facility_id)
    const offset = await page.locator('.facility-map').evaluate((map, index) => {
        const area = map.getBoundingClientRect()
        const marker = map.querySelectorAll('.facility-map-marker')[index].getBoundingClientRect()
        return Math.hypot(marker.x + marker.width / 2 - area.x - area.width / 2, marker.y + marker.height / 2 - area.y - area.height / 2)
    }, facilityIndex)
    expect(offset).toBeLessThan(3)

    // A click anywhere on the row works too.
    await nav.getByRole('button', { name: 'Compare & Audit' }).click()
    await rowOf(page, second.name).getByRole('cell').first().click()
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', second.facility_id)
})

test('shows a clear message when the comparison cannot be loaded', async ({ page }) => {
    // Registered after the test backend redirect, so it takes precedence for this one request.
    await page.route(`${APP_API_URL}/comparison`, (route) => route.fulfill({ status: 500, body: '{}' }))
    // The browser reports the failed request; it is the expected outcome here.
    page.removeAllListeners('console')
    await page.goto('/')
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Compare & Audit' }).click()
    await expect(page.getByRole('alert')).toHaveText('Could not load the facility comparison.')
    await expect(page.getByRole('region', { name: 'Facility comparison table' })).toHaveCount(0)
})

test('distinguishes inventory coverage and shows each sensor independently', async ({ page }) => {
    const fixture = comparison.facilities[0]
    const inventories = ['unavailable', 'incomplete', 'complete']
    const facilities = inventories.map((status, i) => ({
        ...fixture, name: `Synthetic ${status}`, facility_id: `fixture-${i}`, consumer_inventory_status: status,
        consumers: { total: 0, nearest_distance_km: null, verified: 0, by_category: [] },
        thermal: { ...fixture.thermal, published: i === 1, valid_observations: i === 1 ? 8 : 0, data_confidence: 'low' },
        evidence_sources: [
            { source_id: 'landsat', availability: i === 1 ? 'complete' : 'missing', reason: i === 1 ? null : 'No Landsat summary.' },
            { source_id: 'ecostress', availability: ['complete', 'incomplete', 'unavailable'][i],
                reason: [null, 'Partial coverage.', 'Unreadable publication.'][i] },
        ],
        data_gaps: [],
    }))
    await page.route(`${APP_API_URL}/comparison`, (route) => route.fulfill({ json: { ...comparison, facilities } }))
    await openCompare(page)
    for (const [i, facility] of facilities.entries()) {
        const cells = rowOf(page, facility.name).getByRole('cell')
        const inventory = cells.nth(2)
        if (i === 0) await expect(inventory).toHaveText('Inventory unavailable')
        else {
            await expect(inventory).toContainText('0 (0 verified)')
            await expect(page.locator(`#audit-${facility.facility_id}`)).toContainText('None')
            if (i === 1) await expect(inventory).toContainText('Partial inventory')
            else await expect(inventory).not.toContainText('partial')
        }
        const status = ['Available', 'Partly available', 'Unavailable'][i]
        await expect(cells.nth(4).locator('small')).toHaveText(`ECOSTRESS: ${status}`)
        await expect(cells.nth(4).locator('span')).toHaveText(i === 1
            ? 'Landsat: 8 observations, low confidence' : 'Landsat: No published observations')
        const audit = page.getByRole('article', { name: `Sources and data gaps for ${facility.name}` })
        await audit.locator('summary').click()
        await expect(audit.locator('dl div').filter({ has: page.getByText('ECOSTRESS', { exact: true }) }).locator('dd')).toHaveText(status)
    }
})

test('tells phone users that the table scrolls sideways', async ({ page }) => {
    await openCompare(page)
    const hint = page.getByText('Swipe sideways to see every column.')
    await expect(hint).toBeHidden()
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(hint).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})
