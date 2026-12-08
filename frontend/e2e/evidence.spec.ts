import { screeningNote } from '../src/screeningCopy'
import { expect, test } from '@playwright/test'
import { syntheticEcostress } from '../tests/fixtures/ecostress'
import type { APIRequestContext, Page } from '@playwright/test'
import { APP_API_URL, TEST_API_URL as API, useTestBackend, omitIllustration } from './testBackend'

// RH-34: the evidence cards must show exactly what the backend publishes, one card per source.
type EvidenceRecord = {
    evidence_id: string
    indicator: string
    value: number | null
    unit: string | null
    availability: string
    publication_status: string
    valid_observation_count: number | null
    time: { start_date: string | null, end_date: string | null } | null
    quality: { confidence: string | null, limitations: string[] } | null
}
type Evidence = { sources: { source_id: string, availability: 'complete' | 'incomplete' | 'missing' | 'unavailable', reason: string | null, records: EvidenceRecord[] }[] }
type Facility = {
    facility_id: string
    name: string
    public_industrial_data: { reported_electricity_mwh_per_year: number | null, reported_heat_mwh_per_year: number | null, report_year: number | null }
}

// Same formatting as src/evidence.ts.
function formatValue(record: EvidenceRecord) {
    const value = record.value as number
    if (record.unit === '1') return `${(value * 100).toLocaleString('en', { maximumFractionDigits: 1 })}%`
    const number = value.toLocaleString('en', { maximumFractionDigits: 2 })
    return record.unit === '°C' ? `${value > 0 ? '+' : ''}${number} °C` : `${number} ${record.unit}`
}

// Explore mounts the map before analysis opens. Keep these evidence tests offline.
const EMPTY_TILE = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH0QAAAAASUVORK5CYII=', 'base64',
)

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
})

test.afterEach(() => {
    expect(browserErrors, 'errors in the browser console').toEqual([])
})

async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
    const response = await request.get(`${API}${path}`)
    expect(response.ok(), `GET ${path}`).toBe(true)
    return await response.json() as T
}

async function openAnalysis(page: Page, facilityId: string) {
    await page.goto('/')
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Opportunity Analysis' }).click()
    await page.locator('.thermal-selector').getByLabel('Industrial facility').selectOption(facilityId)
    const section = page.getByRole('region', { name: 'Evidence by source' })
    await expect(section.getByRole('article', { name: 'Reported energy data' })).toBeVisible()
    return section
}

test('shows every source of every facility as the backend publishes it', async ({ page, request }) => {
    const { facilities } = await getJson<{ facilities: Facility[] }>(request, '/facilities')
    const section = await openAnalysis(page, facilities[0].facility_id)

    for (const facility of facilities) {
        await page.locator('.thermal-selector').getByLabel('Industrial facility').selectOption(facility.facility_id)
        const evidence = await getJson<Evidence>(request, `/facilities/${facility.facility_id}/evidence`)
        await expect(section.getByRole('article')).toHaveCount(evidence.sources.length + 1)

        for (const source of evidence.sources) {
            const shown = source.records.filter((record) =>
                record.availability === 'available' && record.publication_status === 'approved' && record.value !== null)
            const card = section.locator('article.evidence-card').nth(evidence.sources.indexOf(source))
            const status = { complete: source.records.length ? 'Available' : 'Complete · zero results',
                missing: 'Not published yet', unavailable: 'Unavailable', incomplete: 'Partly available' }[source.availability]
            await expect(card.locator('.evidence-status')).toHaveText(status)
            if (source.reason) await expect(card).toContainText(screeningNote(source.reason))
            for (const summary of await card.locator('.source-method > summary').all()) await summary.click()
            for (const item of shown) {
                const value = card.locator(`[data-evidence-id="${item.evidence_id}"]`)
                const cohort = card.getByRole('region').filter({ has: page.locator(`[data-evidence-id="${item.evidence_id}"]`) })
                await expect(value.locator('strong')).toHaveText(formatValue(item))
                if (item.time?.start_date && item.time.end_date) {
                    await expect(cohort).toContainText(`${item.time.start_date} to ${item.time.end_date}`)
                }
                if (item.valid_observation_count !== null) {
                    await expect(cohort).toContainText(`Usable observations${item.valid_observation_count.toLocaleString('en')}`)
                }
                if (item.quality?.limitations.length) {
                    await expect(cohort.getByText(`Measurement limits (${item.quality.limitations.length})`)).toBeVisible()
                }
            }
        }

        const reported = section.getByRole('article', { name: 'Reported energy data' })
        const data = facility.public_industrial_data
        if (data.reported_electricity_mwh_per_year === null && data.reported_heat_mwh_per_year === null) {
            await expect(reported).toContainText('No public energy figures')
        } else {
            if (data.reported_electricity_mwh_per_year !== null) {
                await expect(reported).toContainText(
                    `${data.reported_electricity_mwh_per_year.toLocaleString('en', { maximumFractionDigits: 0 })} MWh/year`)
            }
            await expect(reported).toContainText(`Reporting year${data.report_year ?? 'Not stated'}`)
            await expect(reported).toContainText('not the same as recoverable waste heat')
        }
    }
})

test('explains value types and keeps sources apart', async ({ page }) => {
    const section = await openAnalysis(page, 'plo_001')
    await expect(section.getByRole('article', { name: 'Reported energy data' })).toBeVisible()
    const landsat = section.getByRole('article', { name: 'Landsat evidence' })
    await expect(landsat.locator('.evidence-values')).toBeHidden()
    await landsat.getByText('Observation details').click()
    await landsat.getByText(/Measurement limits/).click()
    await expect(landsat.locator('details li').first()).toBeVisible()
    // The existing Landsat dashboard stays above the new section.
    await expect(page.locator('.thermal-cards')).toBeVisible()
})

test('a failed evidence request leaves the Landsat dashboard working', async ({ page }) => {
    // Registered after the test backend redirect, so it takes precedence for these requests.
    await page.route(`${APP_API_URL}/facilities/*/evidence`, (route) => route.fulfill({ status: 500, body: '{}' }))
    page.removeAllListeners('console')
    await page.goto('/')
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Opportunity Analysis' }).click()
    const section = page.getByRole('region', { name: 'Evidence by source' })
    await expect(section.getByRole('alert')).toHaveText('Could not load the evidence for this facility.')
    await expect(section.getByRole('article')).toHaveCount(0)
    await expect(page.locator('.thermal-cards')).toBeVisible()
})

test('shows each published ECOSTRESS cohort with its own values, method, quality and product link', async ({ page }) => {
    const source = syntheticEcostress('plo_001')
    await page.route(`${APP_API_URL}/facilities/plo_001/evidence`, (route) => route.fulfill({
        json: { schema_version: 1, facility_id: 'plo_001', sources: [source] },
    }))
    const section = await openAnalysis(page, 'plo_001')
    const card = section.getByRole('article', { name: 'ECOSTRESS evidence' })
    await expect(card.locator('.evidence-status')).toHaveText('Partly available')
    await expect(card).toContainText(screeningNote(source.reason))
    await expect(card.getByRole('region')).toHaveCount(3)
    for (const [index, label] of ['Daytime', 'Nighttime', 'Twilight'].entries()) {
        const record = source.records[index]
        const cohort = card.getByRole('region', { name: `ECOSTRESS · ${label}`, exact: true })
        await expect(cohort.getByRole('heading')).toHaveText(label)
        await cohort.getByText('Observation details').click()
        await expect(cohort.locator('.evidence-values dt')).toHaveText('Median of scene-median surface temperature contrasts')
        await expect(cohort.locator('strong')).toHaveText(['+2.4 °C', '-0.8 °C', '+0.3 °C'][index])
        const meta = (name: string) => cohort.locator('.evidence-meta div').filter({ has: page.getByText(name, { exact: true }) }).locator('dd')
        await expect(meta('Usable observations')).toHaveText(String(record.valid_observation_count))
        await expect(meta('Observation period')).toHaveText(`${record.time.start_date} to ${record.time.end_date}`)
        await expect(meta('Data confidence')).toHaveText(record.quality.confidence ?? 'Not stated')
        await expect(meta('Scientific validation')).toHaveText('provisional')
        await expect(meta('Nominal thermal resolution')).toHaveText('about 70 m')
        await expect(meta('Product grid spacing')).toHaveText('70 m')
        await expect(cohort).toContainText(record.processing.definition)
        await cohort.getByText('Measurement limits (1)').click()
        await expect(cohort.getByRole('listitem')).toHaveText(record.quality.limitations)
        await expect(cohort.getByRole('link')).toHaveAttribute('href', record.source.url)
        await expect(cohort).toContainText(record.provenance.attribution)
    }
})

test('a late evidence response cannot replace the selected facility', async ({ page, request }) => {
    const { facilities: [first, second] } = await getJson<{ facilities: Facility[] }>(request, '/facilities')
    // Hold a completed response so cancellation alone cannot prevent its late delivery.
    await page.addInitScript((id) => {
        const fetchNormally = window.fetch.bind(window)
        window.fetch = async (...args) => {
            const response = await fetchNormally(...args)
            if (!response.url.endsWith(`/facilities/${id}/evidence`)) return response
            const copy = new Response(await response.text(), { headers: response.headers })
            document.documentElement.dataset.evidenceHeld = 'true'
            await new Promise<void>((resolve) => window.addEventListener('release-evidence', () => resolve(), { once: true }))
            return copy
        }
    }, first.facility_id)
    await page.goto('/')
    await page.getByRole('button', { name: 'Opportunity Analysis' }).click()
    const selector = page.locator('.thermal-selector').getByLabel('Industrial facility')
    await selector.selectOption(first.facility_id)
    await expect(page.locator('html')).toHaveAttribute('data-evidence-held', 'true')
    await selector.selectOption(second.facility_id)
    const evidence = page.getByRole('region', { name: 'Evidence by source' })
    const id = (await getJson<Evidence>(request, `/facilities/${second.facility_id}/evidence`)).sources[0].records[0].evidence_id
    const selected = evidence.locator(`[data-evidence-id="${id}"]`)
    await expect(selected).toBeAttached()
    await page.evaluate(async () => {
        window.dispatchEvent(new Event('release-evidence'))
        await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
    })
    await expect(selector).toHaveValue(second.facility_id)
    await evidence.getByText('Observation details').first().click()
    await expect(selected).toBeVisible()
})

test('keeps the previous analysis on screen, dimmed, while another facility loads', async ({ page, request }) => {
    const { facilities: [first, second] } = await getJson<{ facilities: Facility[] }>(request, '/facilities')
    const next = await getJson<{ valid_observations: number }>(request, `/facilities/${second.facility_id}/thermal`)
    let release = () => {}
    const held = new Promise<void>((resolve) => { release = resolve })
    await page.route(`${APP_API_URL}/facilities/${second.facility_id}/thermal`, async (route) => {
        await held
        await route.continue({ url: route.request().url().replace(APP_API_URL, API) })
    })
    await openAnalysis(page, first.facility_id)
    const cards = page.locator('.thermal-cards')
    await expect(cards).toHaveAttribute('aria-busy', 'false')
    const top = (await cards.boundingBox())!.y

    await page.locator('.thermal-selector').getByLabel('Industrial facility').selectOption(second.facility_id)
    await expect(cards).toHaveAttribute('aria-busy', 'true')
    await expect(cards).toBeVisible()
    await expect(page.getByText('Loading thermal analysis...')).toBeAttached()
    // Nothing above the numbers appears or disappears, so the page does not jump.
    expect((await cards.boundingBox())!.y).toBe(top)

    release()
    await expect(cards).toHaveAttribute('aria-busy', 'false')
    await expect(cards.getByRole('article').filter({ hasText: 'Valid observations' }).locator('strong')).toHaveText(String(next.valid_observations))
})
