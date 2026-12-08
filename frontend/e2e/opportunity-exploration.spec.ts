import { consumerDisplayName } from '../src/consumerMatching'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { TEST_API_URL as API, facilityMarker, selectedMarker, consumerResult, useTestBackend, omitIllustration } from './testBackend'

const EMPTY_TILE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)

const mode = (page: Page, name: string) => page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name, exact: true })
const markers = (page: Page) => page.locator('.facility-map-marker')
const sites = (page: Page) => page.locator('.development-site')
const consumers = (page: Page) => page.locator('.consumer-map-marker')
const slider = (page: Page) => page.getByRole('slider', { name: 'Development site radius' })
const searchArea = (page: Page) => page.locator('svg.site-search-area')
const siteDetails = (page: Page, id: string) => page.locator(`.explore-panel[data-site-id="${id}"] .panel-view`)
const selectedSitePath = (page: Page) => sites(page).and(page.locator('[stroke="#ffffff"]'))

// RH-51: the development site filters live in the "Site filters" popover; open it if it is closed.
async function openSiteFilters(page: Page) {
    const toggle = page.getByRole('button', { name: /^Site filters/ })
    if (await toggle.getAttribute('aria-expanded') !== 'true') await toggle.click()
    // Measurements must not catch the short opening animation (scale 0.98 to 1).
    await page.locator('.filter-popover:not([hidden])').evaluate((popover) =>
        Promise.all(popover.getAnimations({ subtree: true }).map((animation) => animation.finished)))
}

type SiteFeature = { properties: { candidate_id: string, associations: { facility_id: string, distance_km: number }[] } }

async function selectSite(page: Page, features: readonly SiteFeature[], id: string) {
    const index = features.findIndex((site) => site.properties.candidate_id === id)
    expect(index).toBeGreaterThanOrEqual(0)
    await expect(sites(page)).toHaveCount(features.length)
    await sites(page).nth(index).dispatchEvent('click')
}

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
    await omitIllustration(page)
    await useTestBackend(page)
    await page.route('https://*.tile.openstreetmap.org/**', (route) => route.fulfill({ contentType: 'image/png', body: EMPTY_TILE }))
})

test('starts with all pilot priority sites and switches layers on a single map without moving it', async ({ page, request }) => {
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const { features } = await (await request.get(`${API}/development-sites`)).json()
    const inventory = await (await request.get(`${API}/consumers`)).json()
    await page.goto('/')
    await expect(mode(page, 'Potential Development Sites')).toHaveAttribute('aria-pressed', 'true')
    await expect(selectedMarker(page)).toHaveCount(0)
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
    await expect(siteDetails(page, features[0].properties.candidate_id)).toBeVisible()
    await expect(selectedSitePath(page)).toHaveCount(1)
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
    await expect(siteDetails(page, features[0].properties.candidate_id)).toBeVisible()
    await expectSameView(page, camera)
    expect(await originalMap?.evaluate((element) => element === document.querySelector('.facility-map'))).toBe(true)
})

test('keeps separate consumer and site selections when switching layers', async ({ page, request }) => {
    const { consumers: inventory } = await (await request.get(`${API}/consumers`)).json()
    const consumer = inventory.find((item: { category: string }) => item.category === 'greenhouse')
    const { features } = await (await request.get(`${API}/development-sites`)).json()
    const siteId = features[0].properties.candidate_id
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })
    const sitePanel = siteDetails(page, siteId)

    await page.goto('/')
    await selectSite(page, features, siteId)
    await expect(sitePanel).toBeVisible()
    await mode(page, 'Existing Consumers').click()
    await expect(sitePanel).toHaveCount(0)
    await consumerResult(page, consumer.consumer_id).click()
    const results = consumerPanel.getByRole('heading', { name: /Potential heat sources within .* \(\d+\)/ })
    await expect(results).toBeVisible()
    const camera = await view(page)

    await mode(page, 'Potential Development Sites').click()
    await expect(consumerPanel).toHaveCount(0)
    await expect(page.locator('.heat-source-line')).toHaveCount(0)
    await expect(sitePanel).toBeVisible()
    await expectSameView(page, camera)

    await mode(page, 'Both').click()
    await expect(page.locator('.explore-panel')).toHaveAttribute('data-consumer-id', consumer.consumer_id)
    await expect(results).toBeVisible()
    await expectSameView(page, camera)

    await mode(page, 'Existing Consumers').click()
    await expect(sitePanel).toHaveCount(0)
    await expect(page.locator('.explore-panel')).toHaveAttribute('data-consumer-id', consumer.consumer_id)
    await expect(results).toBeVisible()
    await expectSameView(page, camera)
})

test('does not restore a consumer excluded by the current filters or facility scope', async ({ page, request }) => {
    const { consumers: inventory } = await (await request.get(`${API}/consumers`)).json()
    const consumer = inventory.find((item: { category: string }) => item.category === 'greenhouse')
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })

    await page.goto('/')
    await mode(page, 'Existing Consumers').click()
    await consumerResult(page, consumer.consumer_id).click()
    await page.getByRole('button', { name: /^Consumer filters/ }).click()
    await page.getByRole('button', { name: /^Greenhouse/ }).click()
    await page.keyboard.press('Escape')
    await mode(page, 'Potential Development Sites').click()
    await mode(page, 'Both').click()
    await expect(page.locator('.consumer-map-marker').first()).toBeAttached()
    await expect(page.locator('.explore-panel[data-consumer-id]')).toHaveCount(0)
    await expect(consumerPanel).toHaveCount(0)

    await page.getByRole('button', { name: 'Reset', exact: true }).click()
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const facility = facilities[0]
    const outOfScope = inventory.find((item: { consumer_id: string }) =>
        !facility.nearby_consumers.some((match: { consumer_id: string }) => match.consumer_id === item.consumer_id))
    const outOfScopePanel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(outOfScope.name)}` })
    await page.locator(`.consumer-map-marker[data-consumer-id="${outOfScope.consumer_id}"]`).dispatchEvent('click')
    await expect(outOfScopePanel).toBeVisible()
    await mode(page, 'Potential Development Sites').click()
    await facilityMarker(page, facility.facility_id).press('Enter')
    await mode(page, 'Both').click()
    await expect(page.locator('.consumer-map-marker').first()).toBeAttached()
    await expect(page.locator('.explore-panel[data-consumer-id]')).toHaveCount(0)
    await expect(outOfScopePanel).toHaveCount(0)
})

test('does not restore a development site excluded by the current facility radius', async ({ page, request }) => {
    const siteId = 'osm_way_87571296'
    const { features } = await (await request.get(`${API}/development-sites?facility_id=plo_002&status=review`)).json()
    await page.goto('/')
    await facilityMarker(page, 'plo_002').press('Enter')
    await openSiteFilters(page)
    await page.getByLabel('Development site screening').selectOption('review')
    await selectSite(page, features, siteId)
    const panel = siteDetails(page, siteId)
    await expect(panel).toBeVisible()
    await openSiteFilters(page)
    await slider(page).fill('2.95')
    await expect(panel).toHaveCount(0)
    await mode(page, 'Existing Consumers').click()
    await mode(page, 'Both').click()
    await expect(selectedSitePath(page)).toHaveCount(0)
    await expect(panel).toHaveCount(0)
})

test('uses the displayed development site radius at the 2.95 km boundary and preserves inclusive filtering', async ({ page, request }) => {
    const id = 'osm_way_87571296'
    const endpoint = '/development-sites?facility_id=plo_002&status=review'
    const distance = 2.987392
    const justBelow = await (await request.get(`${API}${endpoint}&radius_km=2.987391`)).json()
    const exact = await (await request.get(`${API}${endpoint}&radius_km=${distance}`)).json()
    expect(justBelow.features.some((site: SiteFeature) => site.properties.candidate_id === id)).toBe(false)
    const boundary = exact.features.find((site: SiteFeature) => site.properties.candidate_id === id)
    expect(boundary.properties.associations).toContainEqual({ facility_id: 'plo_002', distance_km: distance })

    await page.goto('/')
    await facilityMarker(page, 'plo_002').press('Enter')
    await openSiteFilters(page)
    await page.getByLabel('Development site screening').selectOption('review')
    const overlay = searchArea(page)
    await expect(overlay.locator('path')).not.toHaveAttribute('d', '')
    await expect(page.locator('path.search-radius')).toHaveCount(0)
    const initialStroke = Number(await overlay.locator('g').getAttribute('stroke-width'))
    const footprintPath = await overlay.locator('path').getAttribute('d')
    const camera = await view(page)

    await openSiteFilters(page)
    for (const [radius, included] of [['2.95', false], ['3', true]] as const) {
        const [response] = await Promise.all([
            page.waitForResponse((response) => {
                const url = new URL(response.url())
                return url.pathname === '/development-sites' && url.searchParams.get('radius_km') === radius
            }),
            slider(page).fill(radius),
        ])
        expect(response.ok()).toBe(true)
        const { features, radius_km }: { features: SiteFeature[], radius_km: number } = await response.json()
        expect(radius_km).toBe(Number(radius))
        expect(features.some((site) => site.properties.candidate_id === id)).toBe(included)
        await expect(slider(page)).toHaveValue(radius)
        await expect(slider(page)).toHaveAttribute('aria-valuetext', `${radius} km`)
        await expect(sites(page)).toHaveCount(features.length)
        await expect(overlay.locator('path')).toHaveAttribute('d', footprintPath!)
        expect(Number(await overlay.locator('g').getAttribute('stroke-width')) / initialStroke).toBeCloseTo(Number(radius) / 10)
        await expectSameView(page, camera)
        if (included) {
            await selectSite(page, features, id)
            await expect(siteDetails(page, id)).toBeVisible()
        }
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
    await openSiteFilters(page)
    await page.getByLabel('Development site screening').selectOption('review')
    await expect(page.locator('.development-site-review')).toHaveCount(features.length)
    await expect(page.locator('.development-site-priority')).toHaveCount(0)
    await selectSite(page, features, selectedSite.properties.candidate_id)
    const panel = page.getByRole('region', { name: /^Development site / })
    await expect(panel).toContainText('Availability, flood risk and buildability')
    await expect(panel).toContainText('Electrical infrastructure screening is not automated')
    await panel.getByRole('button', { name: facility.name }).click()
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(mode(page, 'Both')).toHaveAttribute('aria-pressed', 'true')

    const pointRadius = page.locator('path.search-radius')
    const footprintRadius = searchArea(page).locator('g')
    await expect(pointRadius).toHaveCount(1)
    const defaultPointPath = await pointRadius.getAttribute('d')
    await openSiteFilters(page)
    await slider(page).fill('3')
    await expect(pointRadius).toHaveAttribute('d', defaultPointPath!)
    const siteStroke = await footprintRadius.getAttribute('stroke-width')
    await page.getByRole('button', { name: /^Consumer filters/ }).click()
    await page.getByLabel(/Consumer search radius/).fill('2')
    await page.keyboard.press('Escape')
    await expect(footprintRadius).toHaveAttribute('stroke-width', siteStroke!)
    await expect(pointRadius).not.toHaveAttribute('d', defaultPointPath!)
    const scoped = await (await request.get(`${API}/development-sites?facility_id=${facilityId}&status=review&radius_km=3`)).json()
    const matches = await (await request.get(`${API}/consumers?facility_id=${facilityId}&radius_km=2`)).json()
    await expect(sites(page)).toHaveCount(scoped.features.length)
    await expect(consumers(page)).toHaveCount(matches.consumers.length)
    await mode(page, 'Existing Consumers').click()
    await expect(searchArea(page)).toHaveCount(0)
    await mode(page, 'Both').click()
    await openSiteFilters(page)
    await expect(page.getByLabel(/Development site radius/)).toHaveValue('3')
    await expect(page.getByLabel('Development site screening')).toHaveValue('review')
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
    const siteClose = page.getByRole('button', { name: 'Close development site details' })
    if (await siteClose.isVisible()) await siteClose.click()
    // RH-51: the facility opened from the site shows its details; go back to the results, then clear it.
    await page.getByRole('button', { name: 'Back to results' }).click()
    await page.getByRole('button', { name: 'Clear selected facility' }).click()
    await expect(selectedMarker(page)).toHaveCount(0)
    await expect(sites(page)).toHaveCount(features.length)
})

test('map-point and consumer searches reuse RH-43 independently of a facility scope', async ({ page, request }) => {
    const { facilities } = await (await request.get(`${API}/facilities`)).json()
    const facility = facilities[0]
    const { consumers: matches } = await (await request.get(`${API}/consumers?facility_id=${facility.facility_id}`)).json()
    const consumer = matches[0]
    await page.goto('/')
    await mode(page, 'Both').click()
    await facilityMarker(page, facility.facility_id).press('Enter')
    await consumerResult(page, consumer.consumer_id).click()
    const expected = await (await request.get(
        `${API}/heat-sources?latitude=${consumer.coordinates.latitude}&longitude=${consumer.coordinates.longitude}`,
    )).json()
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })
    await expect(consumerPanel.getByRole('listitem').getByRole('button')).toHaveText(expected.heat_sources.map((source: { name: string }) => source.name))
    await expect(markers(page)).toHaveCount(facilities.length)
    await expect(markers(page).and(page.locator('.facility-marker-associated,.facility-marker-selected-associated'))).toHaveCount(expected.heat_sources.length)
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facility.facility_id)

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
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facility.facility_id)
    await expect(mode(page, 'Potential Development Sites')).toHaveAttribute('aria-pressed', 'true')
    await page.getByRole('button', { name: 'Close map-point details' }).click()
    await expect(page.locator('.search-point, .heat-source-line, .search-radius')).toHaveCount(0)
    await expect(searchArea(page)).toHaveCount(1)
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facility.facility_id)
})

for (const width of [375, 768, 1440]) {
    test(`keeps the development site slider dimensions stable at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/')
        await facilityMarker(page, 'plo_002').press('Enter')
        const sliderControl = page.locator('.site-radius-control')
        const filterBox = page.getByRole('group', { name: 'Development site filters' })
        await openSiteFilters(page)
        await expect(slider(page)).toHaveAttribute('step', '0.01')
        await expect(slider(page)).toHaveAttribute('aria-valuetext', '10 km')
        await expect(searchArea(page)).toBeVisible()
        // Bring the popover into view first; otherwise moving the slider scrolls the page and shifts every box.
        await page.evaluate(() => document.fonts.ready)
        await filterBox.scrollIntoViewIfNeeded()
        const before = await Promise.all([filterBox.boundingBox(), sliderControl.boundingBox(), slider(page).boundingBox()])
        await slider(page).fill('4.4')
        await expect(sliderControl.locator('.site-radius-value')).toHaveText('4.4 km')
        await slider(page).press('ArrowRight')
        await expect(slider(page)).toHaveValue('4.41')
        await expect(sliderControl.locator('.site-radius-value')).toHaveText('4.41 km')
        expect(await Promise.all([filterBox.boundingBox(), sliderControl.boundingBox(), slider(page).boundingBox()])).toEqual(before)
        await slider(page).press('End')
        await expect(sliderControl.locator('.site-radius-value')).toHaveText('10 km')
        expect(await Promise.all([filterBox.boundingBox(), sliderControl.boundingBox(), slider(page).boundingBox()])).toEqual(before)
    })
}

test('keeps the latest site radius visible while a previous request is pending', async ({ page, request }) => {
    const endpoint = `${API}/development-sites?facility_id=plo_002&status=review`
    const older = await (await request.get(`${endpoint}&radius_km=9`)).json()
    const latest = await (await request.get(`${endpoint}&radius_km=2.95`)).json()
    expect(older.features.length).toBeGreaterThan(latest.features.length)
    let releasePrevious!: () => void
    const previousGate = new Promise<void>((resolve) => { releasePrevious = resolve })
    let previousFinished!: () => void
    const previousDone = new Promise<void>((resolve) => { previousFinished = resolve })
    await page.route((url) => url.pathname === '/development-sites' && url.searchParams.get('radius_km') === '9', async (route) => {
        await previousGate
        try {
            await route.fulfill({ json: older, headers: { 'access-control-allow-origin': 'http://localhost:5173' } })
        } catch (error) {
            // A canceled browser request may no longer have a route to fulfill.
            if (!/aborted|canceled|closed|Invalid InterceptionId/i.test(String(error))) throw error
        } finally {
            previousFinished()
        }
    })

    await page.goto('/')
    await facilityMarker(page, 'plo_002').press('Enter')
    await openSiteFilters(page)
    await page.getByLabel('Development site screening').selectOption('review')
    const stroke = searchArea(page).locator('g')
    await expect(stroke).toBeVisible()
    const defaultWidth = Number(await stroke.getAttribute('stroke-width'))
    const previousRequest = page.waitForRequest((request) => {
        const url = new URL(request.url())
        return url.pathname === '/development-sites' && url.searchParams.get('radius_km') === '9'
    })
    try {
        await openSiteFilters(page)
        await slider(page).fill('9')
        await previousRequest
        await slider(page).fill('2.95')
        await expect(slider(page)).toHaveAttribute('aria-valuetext', '2.95 km')
        expect(Number(await stroke.getAttribute('stroke-width')) / defaultWidth).toBeCloseTo(0.295)
        await expect(sites(page)).toHaveCount(latest.features.length)
    } finally {
        releasePrevious()
    }
    await previousDone
    await openSiteFilters(page)
    await expect(slider(page)).toHaveValue('2.95')
    await expect(sites(page)).toHaveCount(latest.features.length)
})

test('closes each selection, clears its map state and preserves the other scope and filters', async ({ page, request }) => {
    const facilityId = 'plo_001'
    const [facility, scopedSites, matches] = await Promise.all([
        request.get(`${API}/facilities/${facilityId}`).then((response) => response.json()),
        request.get(`${API}/development-sites?facility_id=${facilityId}&radius_km=7.5`).then((response) => response.json()),
        request.get(`${API}/consumers?facility_id=${facilityId}&radius_km=9`).then((response) => response.json()),
    ])
    const facilityPanel = page.getByRole('region', { name: `Facility profile for ${facility.name}` })
    const popup = page.locator('.leaflet-popup')
    const siteId = scopedSites.features[0].properties.candidate_id
    const consumer = matches.consumers[0]

    await page.goto('/')
    await expect(page.getByRole('combobox', { name: 'Development site', exact: true })).toHaveCount(0)
    await mode(page, 'Both').click()
    await facilityMarker(page, facilityId).press('Enter')
    await expect(facilityPanel).toBeVisible()
    await openSiteFilters(page)
    await slider(page).fill('7.5')
    const consumerFilters = page.getByRole('button', { name: /^Consumer filters/ })
    await consumerFilters.click()
    await page.getByLabel(/Consumer search radius/).fill('9')
    await page.keyboard.press('Escape')
    await expect(consumers(page)).toHaveCount(matches.consumers.length)
    const original = await view(page)

    await consumers(page).first().dispatchEvent('click')
    const consumerPanel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })
    await expect(popup).toHaveCount(1)
    await expect(popup).toContainText(consumerDisplayName(consumer.name))
    await expect(page.locator('.heat-source-line').first()).toBeVisible()
    await consumerPanel.getByRole('button', { name: 'Close consumer details' }).press('Enter')
    await expect(page.getByRole('searchbox')).toBeFocused()
    await expect(page.locator('.explore-panel[data-consumer-id]')).toHaveCount(0)
    await expect(popup).toHaveCount(0)
    await expect(page.locator('.heat-source-line, .consumer-map-marker[stroke="#ffffff"]')).toHaveCount(0)
    await expect(searchArea(page)).toHaveCount(1)
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
    await expectSameView(page, original)

    await selectSite(page, scopedSites.features, siteId)
    await expect(selectedSitePath(page)).toHaveCount(1)
    await siteDetails(page, siteId).getByRole('button', { name: 'Close development site details' }).click()
    await expect(selectedSitePath(page)).toHaveCount(0)
    await expect(markers(page).and(page.locator('.facility-marker-associated,.facility-marker-selected-associated'))).toHaveCount(0)
    await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
    await expect(searchArea(page)).toHaveCount(1)
    await expectSameView(page, original)

    await mode(page, 'Potential Development Sites').click()
    await mode(page, 'Existing Consumers').click()
    await mode(page, 'Both').click()
    await expect(facilityPanel).toBeVisible()
    await expect(page.locator('.explore-panel[data-consumer-id]')).toHaveCount(0)
    await expect(selectedSitePath(page)).toHaveCount(0)
    await markers(page).first().dispatchEvent('click')
    await expect(popup).toContainText(facility.name)
    await facilityPanel.getByRole('button', { name: 'Clear selected facility' }).click()
    await expect(selectedMarker(page)).toHaveCount(0)
    await expect(popup).toHaveCount(0)
    await expect(page.locator('.site-search-area, .search-radius, .facility-map-marker[stroke="#472d1b"]')).toHaveCount(0)
    await expectSameView(page, original)
    await expect(mode(page, 'Both')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('button', { name: /^(Clear facility|Close details)$/ })).toHaveCount(0)

    await facilityMarker(page, facilityId).press('Enter')
    await openSiteFilters(page)
    await expect(slider(page)).toHaveValue('7.5')
    await consumerFilters.click()
    await expect(page.getByLabel(/Consumer search radius/)).toHaveValue('9')
})

test('offers keyboard site selection and keeps source attributions and methodology available', async ({ page, request }) => {
    const publication = await (await request.get(`${API}/development-sites`)).json()
    const errors: string[] = []
    page.on('pageerror', (error) => errors.push(error.message))
    await page.goto('/')
    await expect(sites(page)).toHaveCount(publication.features.length)
    await expect(page.getByText(/industrial facilities loaded|development sites shown in the pilot|Explore industrial facilities,/)).toHaveCount(0)
    // RH-51: sites are chosen from the results list in the side panel.
    const firstSite = page.locator('.explore-panel').getByRole('list', { name: 'Development sites' }).getByRole('button').first()
    await firstSite.focus()
    await expect(firstSite).toBeFocused()
    await page.keyboard.press('Enter')
    const panel = siteDetails(page, publication.features[0].properties.candidate_id)
    const close = panel.getByRole('button', { name: 'Close development site details' })
    await expect(close).toBeFocused()
    await expect(selectedSitePath(page)).toHaveCount(1)
    await page.keyboard.press('Space')
    await expect(panel).toHaveCount(0)
    await expect(firstSite).toBeFocused()

    const sources = page.getByText('Sources and screening limits', { exact: true })
    const details = page.locator('details').filter({ has: sources })
    await expect(details).not.toHaveAttribute('open', '')
    await expect(page.locator('.leaflet-control-attribution').getByRole('link', { name: 'OpenStreetMap' })).toBeVisible()
    await sources.press('Enter')
    await expect(details).toContainText('Parcel distances use the nearest facility footprint')
    await expect(details).toContainText('shaded search area is approximate')
    await expect(details).toContainText('straight-line distances')
    await expect(details).toContainText('flood clearance or buildability')
    for (const source of publication.attribution) {
        await expect(details.getByRole('link', { name: source.name, exact: true })).toHaveAttribute('href', source.url)
    }
    await expect(details).not.toContainText(/RH-\d+/)
    await facilityMarker(page, 'plo_005').press('Enter')
    await expect(page.locator('.leaflet-control-attribution')).toContainText('Copernicus Sentinel-2 data (2026)')
    expect(errors).toEqual([])
})

test('keeps loading, partial data and empty site messages visible', async ({ page, request }) => {
    const data = await (await request.get(`${API}/development-sites`)).json()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    await page.route('**/development-sites*', async (route) => {
        await gate
        await route.fulfill({
            headers: { 'access-control-allow-origin': 'http://localhost:5173' },
            json: { ...data, data_status: 'partial', features: [] },
        })
    })
    try {
        await page.goto('/')
        await expect(page.getByRole('status').filter({ hasText: 'Loading development sites' })).toBeVisible()
    } finally {
        release()
    }
    await expect(page.getByRole('status').filter({ hasText: 'Results may be incomplete' })).toBeVisible()
    await expect(page.getByRole('status').filter({ hasText: 'No published development sites match these filters.' })).toBeVisible()
    await expect(sites(page)).toHaveCount(0)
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
    // The empty list in the side panel says why it is empty.
    await expect(page.locator('.result-group').filter({ hasText: 'Development sites' }))
        .toContainText('Development site data is unavailable.')
    await mode(page, 'Existing Consumers').click()
    await expect(consumers(page)).toHaveCount(inventory.consumers.length)
    await expect(page.getByRole('alert')).toHaveCount(0)
})
