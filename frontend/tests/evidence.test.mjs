import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import {
    adaptEvidenceResponse,
    EvidenceApiError,
    fetchFacilityEvidence,
    formatEvidenceValue,
    formatIndicator,
    formatPeriod,
    formatSourceStatus,
    formatValueClass,
    sourceLimitations,
} from '../src/evidence.ts'

// Fictional evidence records in the RH-31 format, used only to test the interface.
function fictionalRecord(indicator, value, unit, overrides = {}) {
    return {
        evidence_id: `fixture:${indicator}`,
        category: 'thermal',
        level: 'summary',
        source: { id: 'landsat', name: 'Fixture Landsat', product_id: 'Fixture product', product_version: '2',
            url: 'https://example.test/landsat' },
        scope: { kind: 'facility', id: 'fac', nominal_resolution_m: 100 },
        time: { start_date: '2023-03-18', end_date: '2026-11-13', observation_date: null, acquired_at: null },
        indicator, value, unit,
        value_class: 'satellite_derived',
        availability: 'available',
        valid_observation_count: 147,
        processing: { definition: 'Fixture definition.' },
        quality: { confidence: 'low', limitations: ['Shared limitation.', `Only ${indicator}.`] },
        thermal: { platform: 'Fixture', threshold_c: 1.0, time_class: null },
        provenance: { artifact_ref: 'data/fixture.json', attribution: 'Fixture attribution.' },
        publication_status: 'approved',
        ...overrides,
    }
}

const fictionalResponse = () => ({
    schema_version: 1,
    facility_id: 'fac',
    sources: [
        {
            source_id: 'landsat', availability: 'complete', reason: null,
            records: [
                fictionalRecord('mean_p99_lst_contrast', 0.29, '°C'),
                fictionalRecord('p99_lst_contrast_frequency', 0.245, '1'),
                fictionalRecord('draft_indicator', 1, '°C', { publication_status: 'draft' }),
                fictionalRecord('missing_indicator', null, '°C', { availability: 'missing' }),
            ],
        },
        { source_id: 'ecostress', availability: 'missing', reason: 'No approved publication.', records: [] },
    ],
})

test('keeps each source separate and only shows approved, available values', () => {
    const evidence = adaptEvidenceResponse(fictionalResponse())
    assert.equal(evidence.facilityId, 'fac')
    const [landsat, ecostress] = evidence.sources
    assert.equal(landsat.name, 'Fixture Landsat')
    assert.equal(landsat.product, 'Fixture product v2')
    assert.equal(landsat.url, 'https://example.test/landsat')
    assert.deepEqual(landsat.values.map((item) => item.indicator), ['mean_p99_lst_contrast', 'p99_lst_contrast_frequency'])
    const [mean] = landsat.values
    assert.equal(mean.valueClass, 'satellite_derived')
    assert.equal(mean.observationCount, 147)
    assert.equal(mean.confidence, 'low')
    assert.equal(mean.nominalResolutionM, 100)
    assert.equal(mean.attribution, 'Fixture attribution.')

    assert.equal(ecostress.name, 'ECOSTRESS')
    assert.equal(ecostress.availability, 'missing')
    assert.equal(ecostress.reason, 'No approved publication.')
    assert.deepEqual(ecostress.values, [])
    assert.throws(() => adaptEvidenceResponse({ sources: [] }), /Invalid evidence response/)
})

test('formats values with their units, never as recoverable energy', () => {
    assert.equal(formatEvidenceValue({ value: 0.29, unit: '°C' }), '+0.29 °C')
    assert.equal(formatEvidenceValue({ value: -2.53, unit: '°C' }), '-2.53 °C')
    assert.equal(formatEvidenceValue({ value: 0.245, unit: '1' }), '24.5%')
    assert.equal(formatEvidenceValue({ value: 5010000, unit: 'MWh/year' }), '5,010,000 MWh/year')
    assert.equal(formatEvidenceValue({ value: 3, unit: null }), '3')
})

test('names indicators, value types, periods and source status in plain words', () => {
    assert.equal(formatIndicator({ indicator: 'mean_p99_lst_contrast', thresholdC: null }), 'Mean surface temperature contrast')
    assert.equal(formatIndicator({ indicator: 'p99_lst_contrast_frequency', thresholdC: 1 }), 'Share of observations at least 1 °C warmer')
    assert.equal(formatIndicator({ indicator: 'brightness_temperature', thresholdC: null }), 'Brightness temperature')
    assert.equal(formatValueClass('satellite_derived'), 'Satellite-derived')
    assert.equal(formatValueClass('reported'), 'Reported')
    assert.equal(formatValueClass('assumption_based'), 'Assumed')
    assert.equal(formatValueClass(null), 'Type not stated')
    assert.equal(formatPeriod({ startDate: '2023-03-18', endDate: '2026-11-13', observationDate: null }), '2023-03-18 to 2026-11-13')
    assert.equal(formatPeriod({ startDate: null, endDate: null, observationDate: '2024-01-02' }), '2024-01-02')
    assert.equal(formatPeriod({ startDate: null, endDate: null, observationDate: null }), 'Period not stated')
    assert.equal(formatSourceStatus('complete'), 'Available')
    assert.equal(formatSourceStatus('missing'), 'Not published yet')
    assert.equal(formatSourceStatus('incomplete'), 'Partly available')
})

test('lists limitations shared by several values once', () => {
    const [landsat] = adaptEvidenceResponse(fictionalResponse()).sources
    assert.deepEqual(sourceLimitations(landsat),
        ['Shared limitation.', 'Only mean_p99_lst_contrast.', 'Only p99_lst_contrast_frequency.'])
})

test('requests the facility evidence and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url) => {
        calls.push(url)
        return new Response(JSON.stringify(fictionalResponse()))
    })
    const evidence = await fetchFacilityEvidence('http://api.test', 'plo_001')
    assert.equal(calls[0], 'http://api.test/facilities/plo_001/evidence')
    assert.equal(evidence.sources.length, 2)

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 404 }))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /not in the published catalog/)
    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 500 }))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), EvidenceApiError)
    t.mock.method(globalThis, 'fetch', async () => new Response('not json'))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /Could not load the evidence/)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /Could not reach/)
})

test('renders source cards, missing sources and reported data', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { SourceCard, ReportedCard } = await server.ssrLoadModule('/src/components/EvidenceBySource.tsx')
        const [landsat, ecostress] = adaptEvidenceResponse(fictionalResponse()).sources
        const render = (component, props) => renderToStaticMarkup(createElement(component, props))

        const card = render(SourceCard, { source: landsat })
        assert.match(card, /aria-label="Fixture Landsat evidence"/)
        assert.match(card, /class="evidence-status available">Available/)
        assert.match(card, /Mean surface temperature contrast<\/dt><dd><strong>\+0\.29 °C<\/strong><span class="evidence-tag satellite_derived">Satellite-derived/)
        assert.match(card, /24\.5%/)
        assert.match(card, /2023-03-18 to 2026-11-13/)
        assert.match(card, /Usable observations<\/dt><dd>147/)
        assert.match(card, /about 100 m/)
        assert.match(card, /Quality limitations \(3\)/)
        assert.match(card, /href="https:\/\/example\.test\/landsat"/)
        assert.match(card, /Fixture attribution\./)
        assert.doesNotMatch(card, /draft_indicator|Draft/)

        const missing = render(SourceCard, { source: ecostress })
        assert.match(missing, /class="evidence-status">Not published yet/)
        assert.match(missing, /No approved publication\./)
        // A complete source whose values were all filtered out is not shown as available.
        const empty = render(SourceCard, { source: { ...landsat, values: [] } })
        assert.match(empty, /class="evidence-status">Unavailable/)

        const reported = render(ReportedCard, { reported: {
            electricityMwhYear: 5010000, heatMwhYear: null, reportYear: 2022, sourceUrl: 'https://example.test/report' } })
        assert.match(reported, /5,010,000 MWh\/year<\/strong><span class="evidence-tag reported">Reported/)
        assert.match(reported, /Heat<\/dt><dd><span class="evidence-not-reported">Not reported/)
        assert.match(reported, /Reporting year<\/dt><dd>2022/)
        assert.match(reported, /not the same as recoverable waste heat/)
        const none = render(ReportedCard, { reported: { electricityMwhYear: null, heatMwhYear: null, reportYear: null, sourceUrl: null } })
        assert.match(none, /Not reported<\/span>/)
        assert.match(none, /No reported energy figures/)
        assert.match(render(ReportedCard, { reported: null }), /No reported energy figures/)
    } finally {
        await server.close()
    }
})
