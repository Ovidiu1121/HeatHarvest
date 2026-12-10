import { consumerDisplayName } from '../src/consumerMatching'
import { screeningNote } from '../src/screeningCopy'
import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { TEST_API_URL as API_URL, facilityMarker, selectedMarker, consumerResult, useTestBackend, omitIllustration, mockBasemapTiles } from './testBackend'

// Expected values come from the running backend, which reads data/pilot, so data updates don't break tests.
const PILOT_IDS = ['plo_001', 'plo_002', 'plo_003', 'plo_004', 'plo_005']
// Fictional assumptions typed into the report form.
const SCENARIO = { thermal_power_mw: 2.5, hours_per_year: 4000, delivered_fraction: 0.8, price_eur_per_mwh: 50 }

type Facility = {
    facility_id: string
    name: string
    operator: string | null
    facility_source_url: string | null
    consumer_inventory_status: string
    nearby_consumers: {
        consumer_id: string
        name: string
        category: string
        coordinates: { latitude: number, longitude: number }
        distance_km: number
    }[]
    ranking: { opportunity_score: number | null, confidence_score: number | null, reasons: string[] }
    public_industrial_data: {
        reported_electricity_mwh_per_year: number | null
        reported_heat_mwh_per_year: number | null
        report_year: number | null
        source_url: string | null
    }
    satellite_analysis: {
        sensor: string | null
        start_date: string | null
        end_date: string | null
        valid_observations: number
        mean_anomaly_c: number | null
        anomaly_frequency: number | null
        data_confidence: string
        quality_notes: string[]
    }
}

type Observations = { observations: { anomaly_p99_c: number | null }[] }

let browserErrors: string[] = []

test.beforeEach(async ({ page }) => {
    await omitIllustration(page)
    browserErrors = []
    await useTestBackend(page)
    page.on('pageerror', (error) => browserErrors.push(error.message))
    page.on('console', (message) => {
        if (message.type() === 'error') browserErrors.push(message.text())
    })
    await mockBasemapTiles(page)
})

test.afterEach(() => {
    expect(browserErrors, 'errors in the browser console').toEqual([])
})

async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
    const response = await request.get(`${API_URL}${path}`)
    expect(response.ok(), `GET ${path}`).toBe(true)
    return await response.json() as T
}

async function openExplore(page: Page, facilities: Facility[]) {
    await page.goto('/')
    await expect(page.locator('.facility-map-marker')).toHaveCount(facilities.length)
}

const opportunityLayer = (page: Page, name: string) =>
    page.getByRole('group', { name: 'Opportunity layers' }).getByRole('button', { name, exact: true })

// Same formatting as the frontend (ConsumerMatchPanel and consumerMatching.ts).
function formatScore(score: number | null) {
    return score === null ? 'Unavailable' : `${score.toLocaleString('en', { maximumFractionDigits: 1 })} / 100`
}

function formatDistance(distance: number) {
    return `${distance.toLocaleString('en', { maximumFractionDigits: 3 })} km`
}

// RH-51: the Explore results list and plant card round to one decimal.
function formatShort(value: number, unit: string) {
    return `${value.toLocaleString('en', { maximumFractionDigits: 1 })} ${unit}`
}

const results = (page: Page) => page.locator('.explore-panel').getByRole('region', { name: 'Results' })
const consumerRows = (page: Page) => results(page).getByRole('list', { name: 'Consumers' }).locator('.row-title')

async function downloadReport(page: Page) {
    const [request, download] = await Promise.all([
        page.waitForRequest((request) => request.method() === 'POST' && request.url().endsWith('/opportunity-report')),
        page.waitForEvent('download'),
        page.getByRole('button', { name: 'Download report (PDF)' }).click(),
    ])
    const pdf = await readFile(await download.path())
    return { body: request.postDataJSON(), filename: download.suggestedFilename(), pdf }
}

test('the backend serves the five pilot facilities', async ({ request }) => {
    const { facilities } = await getJson<{ facilities: Facility[] }>(request, '/facilities')
    expect(facilities.map((facility) => facility.facility_id)).toEqual(PILOT_IDS)
})

for (const facilityId of PILOT_IDS) {
    test.describe(facilityId, () => {
        let facilities: Facility[]
        let facility: Facility

        test.beforeEach(async ({ request }) => {
            facilities = (await getJson<{ facilities: Facility[] }>(request, '/facilities')).facilities
            facility = await getJson<Facility>(request, `/facilities/${facilityId}`)
        })

        test('explore: shows the consumer matches on the panel and the map', async ({ page }) => {
            await openExplore(page, facilities)
            await opportunityLayer(page, 'Existing Consumers').click()
            await facilityMarker(page, facilityId).press('Enter')

            // RH-51: the plant card shows the name once; the ranking lives in the plant's details.
            const card = page.getByRole('region', { name: `Facility profile for ${facility.name}` })
            await expect(card.getByRole('heading', { name: facility.name })).toBeVisible()
            await card.getByRole('button', { name: 'Details' }).click()
            const panel = page.getByRole('region', { name: `Consumer matches for ${facility.name}` })
            const scores = panel.locator('dl > div')
            await expect(scores.filter({ hasText: 'Preliminary geographic priority' }).locator('dd'))
                .toHaveText(formatScore(facility.ranking.opportunity_score))
            await expect(scores.filter({ hasText: 'Inventory confidence' }).locator('dd'))
                .toHaveText(formatScore(facility.ranking.confidence_score))

            await panel.getByText('Ranking details').click()
            await expect(panel.locator('details').first().getByRole('listitem')).toHaveText(facility.ranking.reasons.map(screeningNote))

            // The consumers are listed in the results, nearest first.
            await page.getByRole('button', { name: 'Back to results' }).click()
            const consumers = facility.nearby_consumers
            await expect(results(page).getByRole('heading', { name: `Consumers (${consumers.length})` })).toBeVisible()
            if (facility.consumer_inventory_status === 'incomplete') {
                await expect(results(page).getByText('Consumer inventory is incomplete. Results are provisional.', { exact: false })).toBeVisible()
            }
            await expect(consumerRows(page)).toHaveText(consumers.map((consumer) => consumerDisplayName(consumer.name)))
            await expect(results(page).getByRole('list', { name: 'Consumers' }).getByRole('button').first())
                .toContainText(formatShort(consumers[0].distance_km, 'km'))

            await expect(page.locator('path.search-radius')).toHaveCount(1)
            await expect(page.locator('.facility-map-marker')).toHaveCount(facilities.length)
            await expect(page.locator('path.consumer-map-marker')).toHaveCount(consumers.length)
        })

        test('explore: selects the facility from its map marker', async ({ page }) => {
            await openExplore(page, facilities)
            const index = facilities.findIndex((item) => item.facility_id === facilityId)
            await page.locator('.facility-map-marker').nth(index).click()

            await expect(page.locator('.leaflet-popup')).toContainText(facility.name)
            await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
            await expect(page.getByRole('region', { name: `Facility profile for ${facility.name}` })).toBeVisible()
        })

        test('explore: shows the facility profile and opens its thermal evidence', async ({ page }) => {
            await openExplore(page, facilities)
            await facilityMarker(page, facilityId).press('Enter')
            // RH-51: the full profile opens from the plant card.
            await page.getByRole('region', { name: `Facility profile for ${facility.name}` }).getByRole('button', { name: 'Details' }).click()

            const profile = page.getByRole('region', { name: `Facility details for ${facility.name}` })
            const field = (name: string) => profile.locator('dl > div').filter({ has: page.getByText(name, { exact: true }) }).locator('dd')
            await expect(profile.getByRole('heading', { name: facility.name })).toBeVisible()
            await expect(field('Operator')).toHaveText(facility.operator ?? 'Unavailable')
            // RH-51: reported figures, satellite status and sources sit on the Evidence tab.
            await profile.getByRole('tab', { name: 'Evidence' }).click()
            if (facility.facility_source_url) {
                await expect(profile.getByRole('link', { name: /^Facility identification/ }))
                    .toHaveAttribute('href', facility.facility_source_url)
            }

            // RH-47: reported figures come with units, a year and a source, or are shown as unavailable.
            const industrial = facility.public_industrial_data
            const reported = industrial.reported_electricity_mwh_per_year
            if (reported === null && industrial.reported_heat_mwh_per_year === null) {
                await expect(profile.getByText('No reported energy figures are available in the public data used by the pilot.')).toBeVisible()
                await expect(profile).not.toContainText('MWh/year')
            } else {
                if (reported !== null) {
                    await expect(field('Reported electricity output'))
                        .toHaveText(`${reported.toLocaleString('en', { maximumSignificantDigits: 8 })} MWh/year`)
                }
                await expect(field('Reporting year')).toHaveText(industrial.report_year === null ? 'Unavailable' : String(industrial.report_year))
                await expect(profile.getByText('They are not verified recoverable waste heat.', { exact: false })).toBeVisible()
                if (industrial.source_url) {
                    const link = field('Source').getByRole('link')
                    await expect(link).toHaveAttribute('href', industrial.source_url)
                    await expect(link).toHaveAttribute('target', '_blank')
                }
            }
            const observations = facility.satellite_analysis.valid_observations
            await expect(field('Observation status')).toHaveText(observations > 0
                ? `${observations.toLocaleString('en')} usable observations published` : 'No published observations')
            await expect(profile.getByRole('link', { name: 'Location on OpenStreetMap' })).toHaveAttribute('target', '_blank')

            await profile.getByRole('tab', { name: 'Overview' }).click()
            await profile.getByRole('button', { name: 'See Thermal Evidence' }).click()
            await expect(page.getByRole('heading', { level: 1, name: 'Opportunity Analysis' })).toBeVisible()
            await expect(page.locator('.thermal-selector').getByLabel('Industrial facility')).toHaveValue(facilityId)
            if (observations > 0) {
                await expect(page.locator('.thermal-cards').getByRole('article').filter({ hasText: 'Valid observations' }).locator('strong'))
                    .toHaveText(String(observations))
            }

            // Going back keeps the selected facility.
            await page.getByRole('button', { name: 'Explore' }).click()
            await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
            // The map stays mounted between pages, so the panel is still on the plant's details.
            await expect(page.getByRole('region', { name: `Facility details for ${facility.name}` })).toBeVisible()
        })

        test('explore: downloads the opportunity report with and without a scenario', async ({ page, request }) => {
            await openExplore(page, facilities)
            await facilityMarker(page, facilityId).press('Enter')
            // RH-51: the plant card's Report button opens the Report tab.
            await page.getByRole('region', { name: `Facility profile for ${facility.name}` }).getByRole('button', { name: 'Details' }).click()
            await page.getByRole('tab', { name: 'Report' }).click()
            const filename = `heatharvest-${facilityId}-opportunity-report.pdf`

            const plain = await downloadReport(page)
            expect(plain.body).toEqual({})
            expect(plain.filename).toBe(filename)
            expect(plain.pdf.subarray(0, 5).toString('latin1')).toBe('%PDF-')
            expect(plain.pdf.subarray(-1024).toString('latin1')).toContain('%%EOF')

            await page.getByLabel('Include a scenario with my assumptions').check()
            await page.getByLabel('Assumed thermal power').fill(String(SCENARIO.thermal_power_mw))
            await page.getByLabel('Operating hours per year').fill(String(SCENARIO.hours_per_year))
            await page.getByLabel('Delivered fraction').fill(String(SCENARIO.delivered_fraction))
            await page.getByLabel('Energy price').fill(String(SCENARIO.price_eur_per_mwh))

            // RH-44: the live estimate comes from the backend's /scenarios endpoint, not a frontend formula.
            const expected = await (await request.post(`${API_URL}/scenarios`, { data: SCENARIO })).json()
            const estimate = page.getByRole('region', { name: 'Live scenario estimate' })
            await expect(estimate.getByText(
                `${expected.estimated_delivered_mwh_year.toLocaleString('en', { maximumSignificantDigits: 8 })} MWh/year`,
            )).toBeVisible()
            await expect(estimate.getByText(
                `${expected.indicative_gross_energy_value_eur_year.toLocaleString('en', { maximumSignificantDigits: 8 })} EUR/year`,
            )).toBeVisible()
            await expect(estimate).toContainText('Hypothetical estimate')

            const withScenario = await downloadReport(page)
            expect(withScenario.body).toEqual({ scenario: SCENARIO })
            expect(withScenario.filename).toBe(filename)
            expect(withScenario.pdf.subarray(0, 5).toString('latin1')).toBe('%PDF-')
            expect(withScenario.pdf.subarray(-1024).toString('latin1')).toContain('%%EOF')
            await expect(page.getByRole('alert')).toHaveCount(0)
        })

        test('opportunity analysis: shows the published thermal evidence', async ({ page, request }) => {
            await page.goto('/')
            await page.getByRole('button', { name: 'Opportunity Analysis' }).click()
            await expect(page.getByRole('heading', { level: 1, name: 'Opportunity Analysis' })).toBeVisible()
            const select = page.locator('.thermal-selector').getByLabel('Industrial facility')
            await expect(select.locator('option')).toHaveText(facilities.map((item) => item.name))
            await select.selectOption(facilityId)

            const analysis = facility.satellite_analysis
            if (analysis.valid_observations === 0) {
                await expect(page.getByText('No published Landsat thermal analysis is available for this facility.')).toBeVisible()
                await expect(page.getByRole('heading', { name: 'Temperature contrast over time' })).toHaveCount(0)
                return
            }

            // Only the Landsat summary cards; the evidence-by-source cards (RH-34) also mention data confidence.
            const card = (title: string) => page.locator('.thermal-cards').getByRole('article').filter({ hasText: title }).locator('strong')
            const mean = analysis.mean_anomaly_c as number
            await expect(card('Mean temperature contrast')).toHaveText(`${mean > 0 ? '+' : ''}${mean.toFixed(2)}°C`)
            await expect(card('Valid observations')).toHaveText(String(analysis.valid_observations))
            await expect(card('Anomaly frequency')).toHaveText(analysis.anomaly_frequency === null
                ? 'N/A' : `${(analysis.anomaly_frequency * 100).toFixed(1)}%`)
            await expect(card('Data confidence')).toHaveText(analysis.data_confidence)

            const { observations } = await getJson<Observations>(request, `/facilities/${facilityId}/thermal/observations`)
            const plotted = observations.filter((row) => Number.isFinite(row.anomaly_p99_c)).length
            await expect(page.getByRole('heading', { name: 'Temperature contrast over time' })).toBeVisible()
            await expect(page.getByText(`${plotted} Landsat observations`)).toBeVisible()
            await expect(page.locator('.thermal-chart-area .recharts-scatter-symbol')).toHaveCount(plotted)

            await expect(page.getByText(`${analysis.start_date} — ${analysis.end_date}`)).toBeVisible()
            await expect(page.locator('.thermal-details li')).toHaveText(analysis.quality_notes.map(screeningNote))
        })
    })
}

// RH-43: from an existing consumer to the industrial facilities within 10 km.
test.describe('heat source discovery', () => {
    type HeatSources = { heat_sources: { facility_id: string, name: string, distance_km: number }[], notes: string[] }
    type Consumer = Facility['nearby_consumers'][number]

    let facilities: Facility[]
    let consumers: Consumer[]
    let consumer: Consumer
    let expected: HeatSources

    test.beforeEach(async ({ request }) => {
        facilities = (await getJson<{ facilities: Facility[] }>(request, '/facilities')).facilities
        consumers = (await getJson<{ consumers: Consumer[] }>(request, '/consumers')).consumers
        consumer = consumers.find((item) => item.category === 'greenhouse') as Consumer
        const { latitude, longitude } = consumer.coordinates
        expected = await getJson<HeatSources>(request, `/heat-sources?latitude=${latitude}&longitude=${longitude}`)
        expect(expected.heat_sources.length).toBeGreaterThan(0)
    })

    async function expectHeatSourcePanel(page: Page) {
        const panel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(consumer.name)}` })
        const sources = expected.heat_sources
        await expect(panel.getByRole('heading', { name: `Potential heat sources within 10 km (${sources.length})` })).toBeVisible()
        const items = panel.getByRole('list', { name: 'Heat sources ordered by distance' }).getByRole('listitem')
        await expect(items.getByRole('button')).toHaveText(sources.map((source) => source.name))
        await expect(items.first()).toContainText(`${formatDistance(sources[0].distance_km)} straight-line distance`)
        await expect(panel).toContainText('not validated pipeline routes')
        await expect(page.locator('path.heat-source-line')).toHaveCount(sources.length)
        return panel
    }

    test('existing consumers: lists and draws the facilities near a consumer, then opens one', async ({ page }) => {
        await openExplore(page, facilities)
        await opportunityLayer(page, 'Existing Consumers').click()
        await expect(opportunityLayer(page, 'Existing Consumers')).toHaveAttribute('aria-pressed', 'true')
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(consumers.length)
        await expect(page.locator('path.search-radius')).toHaveCount(0)
        // Industrial facilities remain selectable under the consumer layer.
        await page.locator('.facility-map-marker').first().dispatchEvent('click')
        await expect(page.getByRole('region', { name: /^Facility profile for/ })).toBeVisible()
        await page.getByRole('button', { name: 'Clear selected facility' }).click()

        await consumerResult(page, consumer.consumer_id).click()
        const panel = await expectHeatSourcePanel(page)

        // Opening a listed facility keeps the opportunity layer active.
        const first = expected.heat_sources[0]
        await panel.getByRole('button', { name: first.name }).click()
        await expect(opportunityLayer(page, 'Existing Consumers')).toHaveAttribute('aria-pressed', 'true')
        await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', first.facility_id)
        // RH-51: opening a listed facility goes straight to its details.
        await expect(page.getByRole('region', { name: `Facility details for ${first.name}` })).toBeVisible()
        await expect(page.locator('path.heat-source-line')).toHaveCount(0)
    })

    test('existing consumers: selects a consumer from its map marker', async ({ page }) => {
        await openExplore(page, facilities)
        await opportunityLayer(page, 'Existing Consumers').click()
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(consumers.length)
        // Markers overlap at this zoom, so the click is sent to the marker itself rather than a screen point.
        const index = consumers.findIndex((item) => item.consumer_id === consumer.consumer_id)
        await page.locator('path.consumer-map-marker').nth(index).dispatchEvent('click')

        await expect(page.locator('.leaflet-popup')).toContainText(consumerDisplayName(consumer.name))
        await expect(page.locator('.explore-panel')).toHaveAttribute('data-consumer-id', consumer.consumer_id)
        await expectHeatSourcePanel(page)
    })
})

test.describe('consumer filters', () => {
    type ConsumerSearch = {
        total: number
        categories: { value: string, count: number }[]
        consumers: { consumer_id: string, name: string, category: string, certainty: string | null }[]
    }
    const facilityId = 'plo_001'
    let facility: Facility
    let all: ConsumerSearch

    test.beforeEach(async ({ request }) => {
        facility = await getJson<Facility>(request, `/facilities/${facilityId}`)
        all = await getJson<ConsumerSearch>(request, '/consumers')
    })

    async function openFacility(page: Page) {
        await page.goto('/')
        await opportunityLayer(page, 'Existing Consumers').click()
        await facilityMarker(page, facilityId).press('Enter')
        await page.getByRole('button', { name: /^Consumer filters/ }).click()
        const filters = page.getByRole('region', { name: 'Consumer filters' })
        await expect(filters).toBeVisible()
        return { filters, panel: results(page) }
    }

    async function expectConsumers(page: Page, _panel: unknown, expected: ConsumerSearch) {
        await expect(consumerRows(page)).toHaveText(expected.consumers.map((item) => consumerDisplayName(item.name)))
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(expected.consumers.length)
    }


    const chip = (filters: ReturnType<Page['getByRole']>, name: string) => filters.getByRole('button', { name: new RegExp(`^${name}`) })

    test('facility scope: all types are shown by default and category chips narrow the list and the map', async ({ page, request }) => {
        const { filters, panel } = await openFacility(page)
        const buttons = filters.locator('.filter-chip')
        await expect(buttons).toHaveCount(all.categories.length + 2)
        for (const button of await buttons.all()) await expect(button).toHaveAttribute('aria-pressed', 'true')
        await expect(filters.getByRole('button', { name: 'Reset filters' })).toBeDisabled()
        await expectConsumers(page, panel, await getJson<ConsumerSearch>(request, `/consumers?facility_id=${facilityId}`))
        const view = await page.locator('.leaflet-map-pane').getAttribute('style')

        await chip(filters, 'Hospital').click()
        await expect(chip(filters, 'Hospital')).toHaveAttribute('aria-pressed', 'false')
        const others = all.categories.map((option) => option.value).filter((value) => value !== 'hospital')
        const expected = await getJson<ConsumerSearch>(request,
            `/consumers?facility_id=${facilityId}&${others.map((value) => `category=${value}`).join('&')}`)
        expect(expected.consumers.length).toBeLessThan(expected.total)
        await expectConsumers(page, panel, expected)
        await expect(panel.getByRole('heading', { name: `Consumers (${expected.consumers.length} of ${expected.total})` })).toBeVisible()
        await expect(filters).toContainText(`${expected.consumers.length} of ${expected.total} consumers in the search area match`)

        // The selected facility, its ranking and the map position stay the same.
        await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
        await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
        expect(await page.locator('.leaflet-map-pane').getAttribute('style')).toBe(view)

        await filters.getByRole('button', { name: 'Reset filters' }).click()
        await expectConsumers(page, panel, await getJson<ConsumerSearch>(request, `/consumers?facility_id=${facilityId}`))
        await expect(panel.getByRole('heading', { name: `Consumers (${facility.nearby_consumers.length})` })).toBeVisible()
    })

    test('facility scope: the radius slider shrinks the search area without moving the map', async ({ page, request }) => {
        const { filters, panel } = await openFacility(page)
        await expectConsumers(page, panel, await getJson<ConsumerSearch>(request, `/consumers?facility_id=${facilityId}`))
        const view = await page.locator('.leaflet-map-pane').getAttribute('style')

        await filters.getByLabel(/Consumer search radius/).fill('3')
        await expect(filters).toContainText('Consumer search radius: 3 km')
        const expected = await getJson<ConsumerSearch>(request, `/consumers?facility_id=${facilityId}&radius_km=3`)
        expect(expected.consumers.length).toBeLessThan(facility.nearby_consumers.length)
        await expectConsumers(page, panel, expected)
        await expect(page.locator('path.search-radius')).toHaveCount(1)
        await expect(filters).toContainText('Geographic priority uses a fixed 10 km radius')
        await expect(selectedMarker(page)).toHaveAttribute('data-facility-id', facilityId)
        expect(await page.locator('.leaflet-map-pane').getAttribute('style')).toBe(view)
    })

    test('facility scope: verification chips and an empty result', async ({ page, request }) => {
        const { filters, panel } = await openFacility(page)
        await expect(filters).toContainText('does not confirm heat demand')

        await chip(filters, 'OpenStreetMap only').click()
        const confirmed = await getJson<ConsumerSearch>(request, `/consumers?facility_id=${facilityId}&certainty=confirmed`)
        expect(confirmed.consumers.length).toBeGreaterThan(0)
        await expectConsumers(page, panel, confirmed)

        await chip(filters, 'Verified site').click()
        await expect(panel).toContainText('None match the current filters.')
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(0)
        await expect(consumerRows(page)).toHaveCount(0)
    })

    test('facility scope: the filters float over the map and close with Escape or an outside click', async ({ page }) => {
        await page.goto('/')
        await opportunityLayer(page, 'Existing Consumers').click()
        await facilityMarker(page, facilityId).press('Enter')
        const toggle = page.getByRole('button', { name: /^Consumer filters/ })
        await expect(toggle).toHaveAttribute('aria-expanded', 'false')
        await expect(page.getByRole('region', { name: 'Consumer filters' })).toHaveCount(0)

        await toggle.click()
        const filters = page.getByRole('region', { name: 'Consumer filters' })
        await expect(filters).toBeVisible()
        const filterBox = (await filters.boundingBox())!
        const mapBox = (await page.locator('.facility-map').boundingBox())!
        expect(filterBox.y + filterBox.height).toBeGreaterThan(mapBox.y)
        expect(filterBox.y).toBeLessThan(mapBox.y + mapBox.height)

        await page.keyboard.press('Escape')
        await expect(filters).toHaveCount(0)
        await expect(toggle).toBeFocused()

        await toggle.click()
        await filters.getByRole('button', { name: /^Hospital/ }).click()
        await page.getByRole('heading', { name: 'Opportunity map' }).click()
        await expect(filters).toHaveCount(0)
        // The button shows how many filters are on, and a quick reset clears them.
        await expect(toggle).toContainText('1')
        await page.getByRole('button', { name: 'Reset', exact: true }).click()
        await expect(page.getByRole('heading', { name: `Consumers (${facility.nearby_consumers.length})` })).toBeVisible()
        await expect(page.getByRole('button', { name: 'Reset', exact: true })).toHaveCount(0)
    })

    test('regional scope: chips narrow the consumers and the radius narrows the facilities found', async ({ page, request }) => {
        await page.goto('/')
        await opportunityLayer(page, 'Existing Consumers').click()
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(all.consumers.length)

        await page.getByRole('button', { name: /^Consumer filters/ }).click()
        const filters = page.getByRole('region', { name: 'Consumer filters' })
        await expect(filters).toContainText('Search distance from the selected consumer')
        await chip(filters, 'Hospital').click()
        const others = all.categories.map((option) => option.value).filter((value) => value !== 'hospital')
        const expected = await getJson<ConsumerSearch>(request, `/consumers?${others.map((value) => `category=${value}`).join('&')}`)
        await expect(page.locator('path.consumer-map-marker')).toHaveCount(expected.consumers.length)
        await expect(filters).toContainText(`${expected.consumers.length} of ${all.total} consumers match`)
        await expect(consumerRows(page)).toHaveText(expected.consumers.map((item) => consumerDisplayName(item.name)))

        await filters.getByLabel(/Consumer search radius/).fill('2')
        await page.keyboard.press('Escape')
        const greenhouse = expected.consumers.find((item) => item.category === 'greenhouse')!
        await consumerResult(page, greenhouse.consumer_id).click()
        const coordinates = all.consumers.find((item) => item.consumer_id === greenhouse.consumer_id) as unknown as
            { coordinates: { latitude: number, longitude: number } }
        const { latitude, longitude } = coordinates.coordinates
        const near = await getJson<{ heat_sources: { name: string }[] }>(request,
            `/heat-sources?latitude=${latitude}&longitude=${longitude}&radius_km=2`)
        const panel = page.getByRole('region', { name: `Heat sources near ${consumerDisplayName(greenhouse.name)}` })
        await expect(panel.getByRole('heading', { name: `Potential heat sources within 2 km (${near.heat_sources.length})` })).toBeVisible()
        await expect(page.locator('path.heat-source-line')).toHaveCount(near.heat_sources.length)

        // Hiding the selected consumer's category keeps it selected and on the map.
        await page.getByRole('button', { name: /^Consumer filters/ }).click()
        await chip(filters, 'Greenhouse').click()
        await expect(page.locator('.explore-panel')).toHaveAttribute('data-consumer-id', greenhouse.consumer_id)
        await expect(panel).toBeVisible()

        // Consumer filters survive a layer switch and apply when a facility is selected.
        await opportunityLayer(page, 'Potential Development Sites').click()
        await expect(page.getByRole('button', { name: /^Consumer filters/ })).toHaveCount(0)
        await facilityMarker(page, facilityId).press('Enter')
        await opportunityLayer(page, 'Both').click()
        await expect(page.getByRole('button', { name: /^Consumer filters/ })).toContainText('3')
    })
})

test('the report is one click away on the facility overview and on Opportunity Analysis', async ({ page, request }) => {
    const facilities = (await getJson<{ facilities: Facility[] }>(request, '/facilities')).facilities
    const facility = facilities[0]
    const filename = `heatharvest-${facility.facility_id}-opportunity-report.pdf`
    const quickDownload = async (scope: ReturnType<Page['locator']>) => {
        const [report, download] = await Promise.all([
            page.waitForRequest((sent) => sent.method() === 'POST' && sent.url().endsWith('/opportunity-report')),
            page.waitForEvent('download'),
            scope.getByRole('button', { name: 'Download PDF report' }).click(),
        ])
        expect(report.postDataJSON()).toEqual({})
        expect(download.suggestedFilename()).toBe(filename)
        const pdf = await readFile(await download.path())
        expect(pdf.subarray(0, 5).toString('latin1')).toBe('%PDF-')
    }

    await openExplore(page, facilities)
    await facilityMarker(page, facility.facility_id).press('Enter')
    await page.getByRole('region', { name: `Facility profile for ${facility.name}` }).getByRole('button', { name: 'Details' }).click()
    const details = page.getByRole('region', { name: `Facility details for ${facility.name}` })
    await expect(details.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
    await expect(details.getByText('To include your own scenario, use the Report tab.')).toBeVisible()
    await quickDownload(details)

    // The Report tab names the next step and the same example audit firms as the PDF.
    const { firms } = await getJson<{ firms: { name: string, url: string }[] }>(request, '/energy-audit-firms')
    expect(firms.length).toBeGreaterThan(0)
    await details.getByRole('tab', { name: 'Report' }).click()
    const nextStep = details.getByRole('region', { name: 'Next step: on-site energy audit' })
    for (const firm of firms) {
        await expect(nextStep.getByRole('link', { name: firm.name, exact: true })).toHaveAttribute('href', firm.url)
    }
    await expect(nextStep).toContainText('not HeatHarvest partners')
    await details.getByRole('tab', { name: 'Overview' }).click()

    await details.getByRole('button', { name: 'See Thermal Evidence' }).click()
    const header = page.locator('.analysis-header')
    await expect(header.getByLabel('Industrial facility')).toHaveValue(facility.facility_id)
    await quickDownload(header)
})
