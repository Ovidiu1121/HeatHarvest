import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { APP_API_URL, TEST_API_URL as API, useTestBackend } from './testBackend'

// RH-34: the evidence cards must show exactly what the backend publishes, one card per source.
type EvidenceRecord = {
    indicator: string
    value: number | null
    unit: string | null
    availability: string
    publication_status: string
    valid_observation_count: number | null
    time: { start_date: string | null, end_date: string | null }
    quality: { confidence: string | null, limitations: string[] } | null
}
type Evidence = { sources: { source_id: string, availability: string, reason: string | null, records: EvidenceRecord[] }[] }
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

let browserErrors: string[] = []

test.beforeEach(async ({ page }) => {
    browserErrors = []
    page.on('pageerror', (error) => browserErrors.push(error.message))
    page.on('console', (message) => {
        if (message.type() === 'error') browserErrors.push(message.text())
    })
    await useTestBackend(page)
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
    await page.getByLabel('Industrial facility').selectOption(facilityId)
    const section = page.getByRole('region', { name: 'Evidence by source' })
    await expect(section.getByRole('article', { name: 'Reported industrial data' })).toBeVisible()
    return section
}

test('shows every source of every facility as the backend publishes it', async ({ page, request }) => {
    const { facilities } = await getJson<{ facilities: Facility[] }>(request, '/facilities')
    const section = await openAnalysis(page, facilities[0].facility_id)

    for (const facility of facilities) {
        await page.getByLabel('Industrial facility').selectOption(facility.facility_id)
        const evidence = await getJson<Evidence>(request, `/facilities/${facility.facility_id}/evidence`)
        await expect(section.getByRole('article')).toHaveCount(evidence.sources.length + 1)

        for (const source of evidence.sources) {
            const shown = source.records.filter((record) =>
                record.availability === 'available' && record.publication_status === 'approved' && record.value !== null)
            const card = section.locator('article.evidence-card').nth(evidence.sources.indexOf(source))
            if (shown.length === 0) {
                await expect(card.locator('.evidence-status')).not.toHaveClass(/available/)
                if (source.reason) await expect(card).toContainText(source.reason)
                continue
            }
            await expect(card.locator('.evidence-status')).toHaveText('Available')
            await expect(card.locator('.evidence-values dd strong')).toHaveText(shown.map(formatValue))
            const [first] = shown
            await expect(card).toContainText(`${first.time.start_date} to ${first.time.end_date}`)
            if (first.valid_observation_count !== null) {
                await expect(card).toContainText(`Usable observations${first.valid_observation_count.toLocaleString('en')}`)
            }
            const limitations = new Set(shown.flatMap((record) => record.quality?.limitations ?? []))
            await expect(card.getByText(`Quality limitations (${limitations.size})`)).toBeVisible()
        }

        const reported = section.getByRole('article', { name: 'Reported industrial data' })
        const data = facility.public_industrial_data
        if (data.reported_electricity_mwh_per_year === null && data.reported_heat_mwh_per_year === null) {
            await expect(reported).toContainText('No reported energy figures')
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
    await expect(section).toContainText('not averaged or compared directly')
    await expect(section.getByRole('list', { name: 'Value types' }).getByRole('listitem')).toHaveCount(3)
    const landsat = section.locator('article.evidence-card').first()
    await landsat.getByText(/Quality limitations/).click()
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
