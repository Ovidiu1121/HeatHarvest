import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { TEST_API_URL as API, useTestBackend } from './testBackend'

const EMPTY_TILE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)

const mode = (page: Page, name: string) => page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name, exact: true })
const markers = (page: Page) => page.locator('.facility-map-marker')
const sites = (page: Page) => page.locator('.development-site')
const consumers = (page: Page) => page.locator('.consumer-map-marker')
const siteSelector = (page: Page) => page.getByLabel('Development site', { exact: true })

async function view(page: Page) {
    return page.locator('.facility-map').evaluate((map) => {
        const area = map.getBoundingClientRect()
        return Array.from(map.querySelectorAll('.facility-map-marker')).slice(0, 2).map((marker) => {
            const point = marker.getBoundingClientRect()
            return [
                point.x + point.width / 2 - area.x - area.width / 2,
                point.y + point.height / 2 - area.y - area.height / 2,
            ]
        })
    })
}

async function expectSameView(page: Page, original: number[][]) {
    await expect.poll(async () => {
        const current = await view(page)
        if (current.length !== original.length) return Number.POSITIVE_INFINITY
        return Math.max(...current.flatMap((point, i) => point.map((coordinate, j) => Math.abs(coordinate - original[i][j]))))
    }).toBeLessThanOrEqual(2)
}

test.beforeEach(async ({ page }) => {
    await useTestBackend(page)
    await page.route('https://*.tile.openstreetmap.org/**', (route) => route.fulfill({ contentType: 'image/png', body: EMPTY_TILE }))
})

test('starts with all pilot priority sites and switches layers on a single map without moving it', async ({ page, request }) => {
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const { features } = await (await request.get(`${API}/development-sites`)).json()
    const inventory = await (await request.get(`${API}/consumers`)).json()
    await page.goto('/')
    await expect(mode(page, 'Potential Development Sites')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByLabel('Industrial facility')).toHaveValue('')
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(sites(page)).toHaveCount(features.length)
    await expect(consumers(page)).toHaveCount(0)
    await expect(page.locator('.development-site-review')).toHaveCount(0)
    const map = page.locator('.facility-map')
    const originalMap = await map.elementHandle()
    const area = (await map.boundingBox())!
    await page.mouse.move(area.x + area.width * 0.45, area.y + area.height * 0.4)
    await page.mouse.down()
    await page.mouse.move(area.x + area.width * 0.55, area.y + area.height * 0.42, { steps: 6 })
    await page.mouse.up()
    await page.getByRole('button', { name: 'Zoom in' }).click()
    await expect(page.locator('.leaflet-zoom-anim')).toHaveCount(0)
    const camera = await view(page)

    await sites(page).first().dispatchEvent('click')
    await expect(siteSelector(page)).toHaveValue(features[0].properties.candidate_id)
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
    await mode(page, 'Existing Consumers').click()
    await expect(page.getByRole('region', { name: /^Development site / })).toHaveCount(0)
    await expect(sites(page)).toHaveCount(0)
    await expect(consumers(page)).toHaveCount(inventory.consumers.length)
    await expect(markers(page)).toHaveCount(facilities.length)
    await expectSameView(page, camera)
    await mode(page, 'Both').click()
    await expect(sites(page)).toHaveCount(features.length)
    await expect(consumers(page)).toHaveCount(inventory.consumers.length)
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(siteSelector(page)).toHaveValue(features[0].properties.candidate_id)
    await expect(page.getByRole('region', { name: /^Development site / })).toBeVisible()
    await expectSameView(page, camera)
    expect(await originalMap?.evaluate((element) => element === document.querySelector('.facility-map'))).toBe(true)
})

test('keeps separate consumer and site selections when switching layers', async ({ page, request }) => {
    const { consumers: inventory } = await (await request.get(`${API}/consumers`)).json()
    const consumer = inventory.find((item: { category: string }) => item.category === 'greenhouse')
    const { features } = await (await request.get(`${API}/development-sites`)).json()
    const siteId = features[0].properties.candidate_id
    const consumerSelect = page.getByLabel('Consumer', { exact: true })
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumer.name}` })
    const sitePanel = page.getByRole('region', { name: `Development site ${siteId}` })

    await page.goto('/')
    await siteSelector(page).selectOption(siteId)
    await expect(sitePanel).toBeVisible()
    await mode(page, 'Existing Consumers').click()
    await expect(sitePanel).toHaveCount(0)
    await consumerSelect.selectOption(consumer.consumer_id)
    const results = consumerPanel.getByRole('heading', { name: /Potential heat sources within .* \(\d+\)/ })
    await expect(results).toBeVisible()
    const camera = await view(page)

    await mode(page, 'Potential Development Sites').click()
    await expect(consumerPanel).toHaveCount(0)
    await expect(page.locator('.heat-source-line')).toHaveCount(0)
    await expect.soft(siteSelector(page)).toHaveValue(siteId)
    await expect.soft(sitePanel).toBeVisible()
    await expectSameView(page, camera)

    await mode(page, 'Both').click()
    await expect(consumerSelect).toHaveValue(consumer.consumer_id)
    await expect(results).toBeVisible()
    await expectSameView(page, camera)

    await mode(page, 'Existing Consumers').click()
    await expect(sitePanel).toHaveCount(0)
    await expect(consumerSelect).toHaveValue(consumer.consumer_id)
    await expect(results).toBeVisible()
    await expectSameView(page, camera)
})

test('does not restore a consumer excluded by the current filters or facility scope', async ({ page, request }) => {
    const { consumers: inventory } = await (await request.get(`${API}/consumers`)).json()
    const consumer = inventory.find((item: { category: string }) => item.category === 'greenhouse')
    const consumerSelect = page.getByLabel('Consumer', { exact: true })
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumer.name}` })

    await page.goto('/')
    await mode(page, 'Existing Consumers').click()
    await consumerSelect.selectOption(consumer.consumer_id)
    await page.getByRole('button', { name: /^Consumer filters/ }).click()
    await page.getByRole('button', { name: /^Greenhouse/ }).click()
    await page.keyboard.press('Escape')
    await mode(page, 'Potential Development Sites').click()
    await mode(page, 'Both').click()
    await expect(consumerSelect.locator('option').nth(1)).toBeAttached()
    await expect(consumerSelect).toHaveValue('')
    await expect(consumerPanel).toHaveCount(0)

    await page.getByRole('button', { name: 'Reset', exact: true }).click()
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const facility = facilities[0]
    const outOfScope = inventory.find((item: { consumer_id: string }) =>
        !facility.nearby_consumers.some((match: { consumer_id: string }) => match.consumer_id === item.consumer_id))
    const outOfScopePanel = page.getByRole('region', { name: `Heat sources near ${outOfScope.name}` })
    await consumerSelect.selectOption(outOfScope.consumer_id)
    await expect(outOfScopePanel).toBeVisible()
    await mode(page, 'Potential Development Sites').click()
    await page.getByLabel('Industrial facility').selectOption(facility.facility_id)
    await mode(page, 'Both').click()
    await expect(consumerSelect.locator('option').nth(1)).toBeAttached()
    await expect(consumerSelect).toHaveValue('')
    await expect(outOfScopePanel).toHaveCount(0)
})

test('does not restore a development site excluded by the current facility radius', async ({ page }) => {
    const siteId = 'osm_way_87571296'
    await page.goto('/')
    await page.getByLabel('Industrial facility').selectOption('plo_002')
    await page.getByLabel('Development site screening').selectOption('review')
    await siteSelector(page).selectOption(siteId)
    const panel = page.getByRole('region', { name: `Development site ${siteId}` })
    await expect(panel).toBeVisible()
    await page.getByRole('slider', { name: /Development site radius/ }).fill('2.95')
    await expect(siteSelector(page).locator(`option[value="${siteId}"]`)).toHaveCount(0)
    await mode(page, 'Existing Consumers').click()
    await mode(page, 'Both').click()
    await expect(siteSelector(page)).toHaveValue('')
    await expect(panel).toHaveCount(0)
})

test('uses the displayed development site radius at the 2.95 km and 3 km boundary', async ({ page }) => {
    await page.goto('/')
    await page.getByLabel('Industrial facility').selectOption('plo_002')
    await page.getByLabel('Development site screening').selectOption('review')
    const boundarySite = siteSelector(page).locator('option[value="osm_way_87571296"]')
    await expect(boundarySite).toHaveCount(1)

    for (const [radius, expectedMatches] of [['2.95', 0], ['3', 1]] as const) {
        const slider = page.getByRole('slider', { name: /Development site radius/ })
        const [response] = await Promise.all([
            page.waitForResponse((response) => {
                const url = new URL(response.url())
                return url.pathname === '/development-sites' && url.searchParams.get('radius_km') === radius
            }),
            slider.fill(radius),
        ])
        expect(response.ok()).toBe(true)
        await expect(slider).toHaveValue(radius)
        await expect(boundarySite).toHaveCount(expectedMatches)
        await expect(slider).toHaveAccessibleName(`Development site radius (${radius} km)`)
        await expect(page.getByText(`${radius} km · minimum polygon-to-facility-footprint distance`, { exact: true })).toBeVisible()
    }
})

test('filters both layers independently and opens associated facilities from a site', async ({ page, request }) => {
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const { features } = await (await request.get(`${API}/development-sites?status=review`)).json()
    const selectedSite = features.find((site: { properties: { associations: unknown[] } }) => site.properties.associations.length > 0)
    const facilityId = selectedSite.properties.associations[0].facility_id
    const facility = facilities.find((item: { facility_id: string }) => item.facility_id === facilityId)
    await page.goto('/')
    await mode(page, 'Both').click()
    await page.getByLabel('Development site screening').selectOption('review')
    await expect(page.locator('.development-site-review')).toHaveCount(features.length)
    await expect(page.locator('.development-site-priority')).toHaveCount(0)
    await siteSelector(page).selectOption(selectedSite.properties.candidate_id)
    const panel = page.getByRole('region', { name: /^Development site / })
    await expect(panel).toContainText('Minimum polygon-to-facility-footprint distance')
    await expect(panel).toContainText('Electrical infrastructure screening is not automated')
    await panel.getByRole('button', { name: facility.name }).click()
    await expect(page.getByLabel('Industrial facility')).toHaveValue(facilityId)
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(mode(page, 'Both')).toHaveAttribute('aria-pressed', 'true')

    await page.getByLabel(/Development site radius/).fill('3')
    await page.getByRole('button', { name: /^Consumer filters/ }).click()
    await page.getByLabel(/Consumer search radius/).fill('2')
    await page.keyboard.press('Escape')
    await expect(page.getByText(/3 km · minimum polygon-to-facility-footprint distance/)).toBeVisible()
    await expect(page.getByText(/2 km · point-based Haversine distance/)).toBeVisible()
    const scoped = await (await request.get(`${API}/development-sites?facility_id=${facilityId}&status=review&radius_km=3`)).json()
    const matches = await (await request.get(`${API}/consumers?facility_id=${facilityId}&radius_km=2`)).json()
    await expect(sites(page)).toHaveCount(scoped.features.length)
    await expect(consumers(page)).toHaveCount(matches.consumers.length)
    await mode(page, 'Existing Consumers').click()
    await mode(page, 'Both').click()
    await expect(page.getByLabel(/Development site radius/)).toHaveValue('3')
    await expect(page.getByLabel('Development site screening')).toHaveValue('review')
    await expect(page.getByLabel('Industrial facility')).toHaveValue(facilityId)
    await page.getByRole('button', { name: 'Clear facility' }).click()
    await expect(page.getByLabel('Industrial facility')).toHaveValue('')
    await expect(sites(page)).toHaveCount(features.length)
})

test('map-point and consumer searches reuse RH-43 independently of a facility scope', async ({ page, request }) => {
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const facility = facilities[0]
    const { consumers: matches } = await (await request.get(`${API}/consumers?facility_id=${facility.facility_id}`)).json()
    const consumer = matches[0]
    await page.goto('/')
    await mode(page, 'Both').click()
    await page.getByLabel('Industrial facility').selectOption(facility.facility_id)
    await page.getByLabel('Consumer', { exact: true }).selectOption(consumer.consumer_id)
    const expected = await (await request.get(
        `${API}/heat-sources?latitude=${consumer.coordinates.latitude}&longitude=${consumer.coordinates.longitude}`,
    )).json()
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumer.name}` })
    await expect(consumerPanel.getByRole('listitem').getByRole('button')).toHaveText(expected.heat_sources.map((source: { name: string }) => source.name))
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(markers(page).and(page.locator('[stroke="#2b70cd"]'))).toHaveCount(expected.heat_sources.length)
    await expect(page.getByLabel('Industrial facility')).toHaveValue(facility.facility_id)

    await mode(page, 'Potential Development Sites').click()
    await expect(consumerPanel).toHaveCount(0)
    await page.getByRole('button', { name: 'Search from map point' }).click()
    const [lookup] = await Promise.all([
        page.waitForRequest((lookup) => new URL(lookup.url()).pathname === '/heat-sources'),
        page.locator('.facility-map').click({ position: { x: 180, y: 180 } }),
    ])
    expect(new URL(lookup.url()).searchParams.has('facility_id')).toBe(false)
    await expect(page.getByRole('region', { name: 'Heat sources near selected map point' })).toBeVisible()
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(consumers(page)).toHaveCount(0)
    await expect(page.getByLabel('Industrial facility')).toHaveValue(facility.facility_id)
    await expect(mode(page, 'Potential Development Sites')).toHaveAttribute('aria-pressed', 'true')
})

test('an unavailable site publication leaves existing consumer exploration usable', async ({ page, request }) => {
    const inventory = await (await request.get(`${API}/consumers`)).json()
    await page.route('**/development-sites*', (route) => route.fulfill({
        status: 503,
        headers: { 'access-control-allow-origin': 'http://localhost:5173' },
        json: { detail: 'Development site data is unavailable.' },
    }))
    await page.goto('/')
    await expect(page.getByRole('alert')).toHaveText('Development site data is unavailable.')
    await mode(page, 'Existing Consumers').click()
    await expect(consumers(page)).toHaveCount(inventory.consumers.length)
    await expect(page.getByRole('alert')).toHaveCount(0)
})
