import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import {
    adaptComparisonResponse,
    byPriority,
    ComparisonApiError,
    fetchComparison,
    formatCategories,
    formatKm,
    formatPriority,
    formatSites,
    formatThermal,
    sharedGapNote,
    sharedGaps,
} from '../src/comparison.ts'

// Fictional facilities, used only to test the interface.
function fictionalRow(id, overrides = {}) {
    return {
        facility_id: id,
        name: `Fictional facility ${id}`,
        industrial_sector: 'Fixture sector',
        operator: 'Fixture operator',
        coordinates: { latitude: 44.5, longitude: 26.1 },
        ranking: { opportunity_score: 76.0613, confidence_score: null, reasons: [] },
        consumer_inventory_status: 'incomplete',
        consumers: {
            total: 3, nearest_distance_km: 2.3939, verified: 1,
            by_category: [{ value: 'greenhouse', count: 1 }, { value: 'hospital', count: 2 }],
        },
        development_sites: { availability: 'available', radius_km: 10, priority: 4, review: 2, reason: null },
        thermal: { published: true, valid_observations: 147, data_confidence: 'low', sensor: 'Landsat 8/9',
            start_date: '2023-03-18', end_date: '2026-11-13' },
        public_industrial_data: { reported_electricity_mwh_per_year: 5010000, reported_heat_mwh_per_year: null,
            report_year: 2022, source_url: 'https://example.test/report' },
        evidence_sources: [
            { source_id: 'landsat', availability: 'complete', reason: null },
            { source_id: 'ecostress', availability: 'missing', reason: 'No approved publication.' },
        ],
        data_gaps: ['No inventory confidence score is available.', 'ECOSTRESS: No approved publication.'],
        ...overrides,
    }
}

const fictionalResponse = (rows) => ({
    consumer_radius_km: 10, facilities: rows, notes: ['Indicators are shown side by side.'],
})

const bare = fictionalRow('bare', {
    industrial_sector: null, coordinates: { latitude: null, longitude: null },
    ranking: { opportunity_score: null, confidence_score: null, reasons: [] },
    consumers: { total: 0, nearest_distance_km: null, verified: 0, by_category: [] },
    development_sites: { availability: 'unavailable', radius_km: null, priority: null, review: null, reason: 'No screening.' },
    thermal: { published: false, valid_observations: 0, data_confidence: 'unknown', sensor: null, start_date: null, end_date: null },
    public_industrial_data: { reported_electricity_mwh_per_year: null, reported_heat_mwh_per_year: null, report_year: null, source_url: null },
    evidence_sources: [], data_gaps: [],
})

test('adapts the comparison and keeps missing values as missing', () => {
    const comparison = adaptComparisonResponse(fictionalResponse([fictionalRow('one'), { facility_id: '', name: 'No id' }, bare]))
    assert.deepEqual(comparison.facilities.map((row) => row.id), ['one', 'bare'])
    const [one, missing] = comparison.facilities
    assert.deepEqual(one.position, [44.5, 26.1])
    assert.equal(one.consumers.verified, 1)
    assert.deepEqual(one.consumers.byCategory, [{ category: 'greenhouse', count: 1 }, { category: 'hospital', count: 2 }])
    assert.equal(one.reported.sourceUrl, 'https://example.test/report')
    assert.equal(missing.position, null)
    assert.equal(missing.opportunityScore, null)
    assert.equal(missing.thermal.dataConfidence, null)
    assert.equal(missing.sites.priority, null)
    assert.throws(() => adaptComparisonResponse({}), /Invalid comparison response/)
})

test('uses inventory coverage to distinguish genuine zeros, missing counts and absent categories', () => {
    const adapt = (status, consumers) => adaptComparisonResponse(fictionalResponse([
        fictionalRow('fixture', { consumer_inventory_status: status, consumers }),
    ])).facilities[0].consumers
    const zeros = { total: 0, nearest_distance_km: null, verified: 0, by_category: [] }
    for (const status of ['complete', 'incomplete']) {
        assert.deepEqual(adapt(status, zeros), { total: 0, nearestKm: null, verified: 0, byCategory: [] })
        assert.deepEqual(adapt(status, { total: -1, verified: 0.5 }), {
            total: null, nearestKm: null, verified: null, byCategory: null,
        })
        assert.equal(adapt(status, { by_category: [{ value: 'hospital', count: null }] }).byCategory, null)
    }
    for (const status of ['unavailable', undefined]) {
        assert.deepEqual(adapt(status, zeros), { total: null, nearestKm: null, verified: null, byCategory: null })
    }
    assert.equal(formatCategories(null), 'Categories not available')
})

test('formats indicators in plain words without inventing values', () => {
    assert.equal(formatPriority(76.0613), '76.1 / 100')
    assert.equal(formatPriority(null), 'Not available')
    assert.equal(formatKm(2.3939), '2.39 km')
    assert.equal(formatKm(null), 'Not available')
    assert.equal(formatCategories([{ category: 'greenhouse', count: 1 }, { category: 'swimming_pool', count: 2 }]),
        'Swimming pool 2 · Greenhouse 1')
    assert.equal(formatCategories([]), 'None')
    const [one, missing] = adaptComparisonResponse(fictionalResponse([fictionalRow('one'), bare])).facilities
    assert.equal(formatSites(one.sites), '4 priority · 2 to review')
    assert.equal(formatSites(missing.sites), 'Not available')
    assert.equal(formatThermal(one.thermal), '147 observations, low confidence')
    assert.equal(formatThermal(missing.thermal), 'No published observations')
})

test('finds the gaps every facility shares', () => {
    const rows = adaptComparisonResponse(fictionalResponse([
        fictionalRow('a', { data_gaps: ['Shared gap.', 'Only a.'] }),
        fictionalRow('b', { data_gaps: ['Only b.', 'Shared gap.'] }),
    ])).facilities
    assert.deepEqual(sharedGaps(rows), ['Shared gap.'])
    assert.deepEqual(sharedGaps(rows.slice(0, 1)), [])
    // Shown once for the whole pilot, a gap does not speak of "this facility".
    assert.equal(sharedGapNote('ECOSTRESS observations are not yet available for this facility.'),
        'ECOSTRESS observations are not yet available for any pilot facility.')
})

test('ranks facilities by geographic priority, unscored ones last', () => {
    const rows = adaptComparisonResponse(fictionalResponse([
        fictionalRow('low', { ranking: { opportunity_score: 40, confidence_score: null, reasons: [] } }),
        fictionalRow('none', { ranking: { opportunity_score: null, confidence_score: null, reasons: [] } }),
        fictionalRow('high', { ranking: { opportunity_score: 90, confidence_score: null, reasons: [] } }),
    ])).facilities
    assert.deepEqual(byPriority(rows).map((row) => row.id), ['high', 'low', 'none'])
    assert.deepEqual(rows.map((row) => row.id), ['low', 'none', 'high'])
})

test('requests /comparison and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url) => {
        calls.push(url)
        return new Response(JSON.stringify(fictionalResponse([fictionalRow('one')])))
    })
    const comparison = await fetchComparison('http://api.test')
    assert.equal(calls[0], 'http://api.test/comparison')
    assert.equal(comparison.facilities.length, 1)

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 500 }))
    await assert.rejects(fetchComparison('http://api.test'), ComparisonApiError)
    t.mock.method(globalThis, 'fetch', async () => new Response('not json'))
    await assert.rejects(fetchComparison('http://api.test'), /Could not load the facility comparison/)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchComparison('http://api.test'), /Could not reach/)
})

test('renders the comparison table and the audit cards', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { ComparisonTable, AuditCard } = await server.ssrLoadModule('/src/components/CompareAudit.tsx')
        const comparison = adaptComparisonResponse(fictionalResponse([fictionalRow('one'), bare]))

        const table = renderToStaticMarkup(createElement(ComparisonTable, { comparison, onOpenFacility: () => {} }))
        assert.match(table, /aria-label="Facility comparison table"/)
        assert.match(table, /Consumers within 10 km/)
        assert.match(table, /<button[^>]*>Fictional facility one<\/button>/)
        assert.match(table, /76\.1 \/ 100/)
        assert.match(table, /<strong>3<\/strong> \(1 verified\)/)
        assert.match(table, /4 priority · 2 to review/)
        assert.match(table, /Electricity: 5,010,000 MWh\/year/)
        assert.match(table, /class="missing">Heat: Not reported/)
        assert.match(table, /href="#audit-one"[^>]*>2 gaps/)
        assert.match(table, /class="missing">Not available<\/td>/)
        assert.match(table, /Sector not available/)

        const card = renderToStaticMarkup(createElement(AuditCard, { facility: comparison.facilities[0] }))
        assert.match(card, /Hospital 2 · Greenhouse 1/)
        assert.match(card, /id="audit-one"/)
        assert.match(card, /Landsat<\/dt><dd class="available">Available · 2023-03-18 to 2026-11-13/)
        assert.match(card, /ECOSTRESS<\/dt><dd class="missing">Not published yet/)
        assert.match(card, /Public report \(2022\)/)
        assert.match(card, /<li>ECOSTRESS: No approved publication\.<\/li>/)
        const empty = renderToStaticMarkup(createElement(AuditCard, { facility: comparison.facilities[1] }))
        assert.match(empty, /No public source/)
        assert.match(empty, /No screening\./)
        assert.match(empty, /No missing values for the indicators above/)
        const split = renderToStaticMarkup(createElement(AuditCard, {
            facility: comparison.facilities[0], shared: ['No inventory confidence score is available.'] }))
        assert.match(split, /Also missing for this facility/)
        assert.doesNotMatch(split, /No inventory confidence score/)
        assert.match(split, /ECOSTRESS: No approved publication/)
    } finally {
        await server.close()
    }
})
