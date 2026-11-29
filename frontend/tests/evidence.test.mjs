import assert from 'node:assert/strict'
import test from 'node:test'
import { syntheticEcostress } from './fixtures/ecostress.ts'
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
} from '../src/evidence.ts'

// Fictional evidence records in the RH-31 format, used only to test the interface.
function fictionalRecord(indicator, value, unit, overrides = {}) {
    return {
        evidence_id: `fixture:${indicator}`,
        category: 'thermal',
        level: 'summary',
        source: { id: 'landsat', name: 'Fixture Landsat', product_id: 'Fixture product', product_version: '2',
            url: 'https://example.test/landsat' },
        scope: { kind: 'facility', id: 'fac', nominal_resolution_m: 100, grid_spacing_m: 30 },
        time: { start_date: '2023-03-18', end_date: '2026-11-13', observation_date: null, acquired_at: null },
        indicator, value, unit,
        value_class: 'satellite_derived',
        availability: 'available',
        valid_observation_count: 147,
        processing: { method_id: 'fixture', definition: `Definition of ${indicator}.` },
        quality: { confidence: 'low', limitations: ['Shared limitation.'] },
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
            coverage_scope: { description: 'Fixture Landsat summaries.', artifact_ref: 'data/fixture.json' },
            records: [
                fictionalRecord('mean_p99_lst_contrast', 0.29, '°C'),
                fictionalRecord('p99_lst_contrast_frequency', 0.245, '1'),
            ],
        },
        { source_id: 'ecostress', availability: 'missing', reason: 'No approved publication.', records: [] },
    ],
})

test('shares matching Landsat metadata and keeps indicator definitions on their own values', () => {
    const { facilityId, sources: [landsat, ecostress] } = adaptEvidenceResponse(fictionalResponse())
    assert.equal(facilityId, 'fac')
    assert.equal(landsat.cohorts.length, 1)
    const [{ metadata, values }] = landsat.cohorts
    assert.deepEqual(values.map((v) => v.indicator), ['mean_p99_lst_contrast', 'p99_lst_contrast_frequency'])
    assert.deepEqual(values.map((v) => v.definition), values.map((v) => `Definition of ${v.indicator}.`))
    assert.equal(metadata.product, 'Fixture product v2')
    assert.equal(metadata.url, 'https://example.test/landsat')
    assert.equal(metadata.observationCount, 147)
    assert.equal(metadata.nominalResolutionM, 100)
    assert.equal(metadata.gridSpacingM, 30)
    assert.equal(metadata.confidence, 'low')
    assert.equal(metadata.timeClass, null)
    assert.equal(ecostress.availability, 'missing')
    assert.deepEqual(ecostress.cohorts, [])
})

test('splits same-source records when time, provenance, quality, method or spatial scope changes', () => {
    for (const change of [
        { thermal: { time_class: 'night' } }, { valid_observation_count: 12 }, { time: { start_date: '2025-01-01' } },
        { source: { id: 'landsat', name: 'Other product', url: 'https://example.test/other' } },
        { scope: { kind: 'facility', id: 'fac', support: 'Other area' } },
        { quality: { limitations: ['Separate issue.'] } },
        { processing: { method_id: 'other', definition: 'Other definition.' } },
        { provenance: { artifact_ref: 'data/other.json' } },
    ]) {
        const response = fictionalResponse()
        Object.assign(response.sources[0].records[1], change)
        assert.equal(adaptEvidenceResponse(response).sources[0].cohorts.length, 2, JSON.stringify(change))
    }
})

test('requires a supported envelope, unique source IDs and the requested facility', () => {
    for (const response of [{}, { schema_version: 1, facility_id: 'fac' },
        ...[undefined, '1', 2].map((schema_version) => ({ ...fictionalResponse(), schema_version })),
        { ...fictionalResponse(), facility_id: 'other' },
        { ...fictionalResponse(), sources: [...fictionalResponse().sources, fictionalResponse().sources[0]] },
    ]) assert.throws(() => adaptEvidenceResponse(response, 'fac'))
})

test('a malformed or unpublished record cannot supply metadata or hide valid siblings', () => {
    for (const change of [{ publication_status: 'draft' }, { publication_status: 'research' },
        { scope: { kind: 'facility', id: 'other' } }, { source: { id: 'unexpected' } }, { value: '1' }]) {
        const response = fictionalResponse()
        Object.assign(response.sources[0].records[0], change)
        const [source] = adaptEvidenceResponse(response).sources
        assert.equal(source.invalid, true)
        assert.deepEqual(source.cohorts.flatMap((c) => c.values.map((v) => v.indicator)), ['p99_lst_contrast_frequency'])
    }
})
test('formats values with their units, never as recoverable energy', () => {
    assert.equal(formatEvidenceValue({ value: 0.29, unit: '°C' }), '+0.29 °C')
    assert.equal(formatEvidenceValue({ value: -2.53, unit: '°C' }), '-2.53 °C')
    assert.equal(formatEvidenceValue({ value: 0.245, unit: '1' }), '24.5%')
    assert.equal(formatEvidenceValue({ value: 5010000, unit: 'MWh/year' }), '5,010,000 MWh/year')
    assert.equal(formatEvidenceValue({ value: 3, unit: null }), '3')
})

test('names indicators, value types, periods and source status in plain words', () => {
    assert.equal(formatIndicator({ indicator: 'mean_p99_lst_contrast', thresholdC: null }), 'Mean p99 surface temperature contrast')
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

test('requests the facility evidence and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url) => {
        calls.push(url)
        return new Response(JSON.stringify(fictionalResponse()))
    })
    const evidence = await fetchFacilityEvidence('http://api.test', 'fac')
    assert.equal(calls[0], 'http://api.test/facilities/fac/evidence')
    assert.equal(evidence.sources.length, 2)
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'other'), EvidenceApiError)

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 404 }))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /not in the published catalog/)
    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 500 }))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), EvidenceApiError)
    t.mock.method(globalThis, 'fetch', async () => new Response('not json'))
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /Could not load the evidence/)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchFacilityEvidence('http://api.test', 'x'), /Could not reach/)
})

let server
let SourceCard
let ReportedCard
test.before(async () => {
    server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    const components = await server.ssrLoadModule('/src/components/EvidenceBySource.tsx')
    SourceCard = components.SourceCard
    ReportedCard = components.ReportedCard
})
test.after(async () => { await server?.close() })

const render = (component, props) => renderToStaticMarkup(createElement(component, props))
const renderSource = (source) => render(SourceCard, {
    source: adaptEvidenceResponse({ schema_version: 1, facility_id: 'fac', sources: [source] }).sources[0],
})

test('renders the shared Landsat count once and keeps both published indicators', () => {
    const [landsat] = adaptEvidenceResponse(fictionalResponse()).sources
    const card = render(SourceCard, { source: landsat })
    assert.match(card, /aria-label="Landsat evidence"/)
    assert.match(card, /class="evidence-status available">Available/)
    assert.match(card, /Mean p99 surface temperature contrast<\/dt><dd><strong>\+0\.29 °C<\/strong><span class="evidence-tag satellite_derived">Satellite-derived/)
    assert.match(card, /24\.5%/)
    assert.match(card, /2023-03-18 to 2026-11-13/)
    assert.match(card, /Usable observations<\/dt><dd>147/)
    assert.match(card, /about 100 m/)
    assert.match(card, /Quality limitations \(1\)/)
    assert.match(card, /href="https:\/\/example\.test\/landsat"/)
    assert.match(card, /Fixture attribution\./)
    assert.equal(card.match(/Usable observations/g).length, 1)
    assert.match(card, /Product grid spacing<\/dt><dd>30 m/)
})

test('distinguishes missing, unavailable, evaluated empty and malformed publications', () => {
    const [, ecostress] = adaptEvidenceResponse(fictionalResponse()).sources
    const missing = render(SourceCard, { source: ecostress })
    assert.match(missing, /class="evidence-status">Not published yet/)
    assert.match(missing, /No approved publication\./)
    const published = fictionalResponse().sources[0]
    const empty = renderSource({ ...published, records: [] })
    assert.match(empty, /Complete · zero results/)
    assert.match(empty, /Coverage: Fixture Landsat summaries/)
    for (const change of [{ records: [{}] }, { records: null }, { records: [], coverage_scope: null }]) {
        const malformed = renderSource({ ...published, ...change })
        assert.match(malformed, /Publication data error/)
        assert.doesNotMatch(malformed, /zero results/)
    }
    const unavailable = renderSource({ source_id: 'ecostress', availability: 'unavailable', reason: 'Unreadable file.', records: [] })
    assert.match(unavailable, />Unavailable</)
    assert.match(unavailable, /Unreadable file/)
})

test('explains partial publications with and without usable indicators and preserves unknowns', () => {
    const partial = syntheticEcostress('fac')
    assert.match(renderSource(partial), /Twilight confidence has not been assessed/)
    const malformed = renderSource({ ...partial, records: [{}] })
    assert.match(malformed, /Publication data error/)
    assert.doesNotMatch(malformed, /No usable values were published/)
    const absent = { ...partial.records[0], value: null, availability: 'missing', reason: 'No qualifying scenes.' }
    const mixed = renderSource({ ...partial, records: [absent, partial.records[1]] })
    assert.match(mixed, /No qualifying scenes/)
    assert.match(mixed, /-0\.8 °C/)
    assert.doesNotMatch(mixed, /No usable values were published/)
    const noValues = renderSource({ ...partial, records: [absent] })
    assert.match(noValues, /Partly available/)
    assert.match(noValues, /No usable values were published/)
    assert.match(noValues, /No qualifying scenes/)
    assert.doesNotMatch(noValues, /0 °C/)
    const unknownTime = renderSource({ ...partial, records: [{ ...partial.records[0], thermal: null, time: null,
        valid_observation_count: null, quality: null }] })
    assert.match(unknownTime, /Unknown time of day/)
    assert.match(unknownTime, /Period not stated/)
    assert.match(unknownTime, /Usable observations<\/dt><dd>Not stated/)
    assert.doesNotMatch(unknownTime, /Daytime/)
})

test('renders reported energy separately', () => {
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
})
