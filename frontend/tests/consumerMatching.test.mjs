import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { adaptFacilitiesResponse, formatConsumerCategory, formatConsumerCertainty, formatConsumerDistance, SEARCH_RADIUS_KM } from '../src/consumerMatching.ts'

const coordinates = { latitude: 44, longitude: 26 }

function fictionalFacility(overrides = {}) {
    return { facility_id: 'fixture-facility', name: 'Fictional facility', coordinates, ...overrides }
}

function fictionalConsumer(id, distance, overrides = {}) {
    return {
        consumer_id: id,
        name: `Fictional consumer ${id}`,
        category: 'Fixture category',
        coordinates,
        distance_km: distance,
        ...overrides,
    }
}

test('keeps independent results when switching between facilities', () => {
    const [first, second] = adaptFacilitiesResponse({ facilities: [
        fictionalFacility({ facility_id: 'fixture-one', nearby_consumers: [fictionalConsumer('one-match', 3)] }),
        fictionalFacility({ facility_id: 'fixture-two', nearby_consumers: [fictionalConsumer('two-match', 1)] }),
    ] })

    assert.equal(first.id, 'fixture-one')
    assert.deepEqual(first.matching.consumers.map(({ id }) => id), ['one-match'])
    assert.equal(second.id, 'fixture-two')
    assert.deepEqual(second.matching.consumers.map(({ id }) => id), ['two-match'])
})

test('sorts known distances first and includes exactly 10 km', () => {
    assert.equal(SEARCH_RADIUS_KM, 10)
    const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility({
        nearby_consumers: [
            fictionalConsumer('unknown', null), fictionalConsumer('boundary', 10),
            fictionalConsumer('outside', 10.0001), fictionalConsumer('near', 1.25),
            fictionalConsumer('same-site', 0),
        ],
    })] })

    assert.deepEqual(facility.matching.consumers.map(({ id, distanceKm }) => [id, distanceKm]), [
        ['same-site', 0], ['near', 1.25], ['boundary', 10], ['unknown', null],
    ])
    assert.equal(formatConsumerDistance(0), '0 km')
    assert.equal(formatConsumerDistance(null), 'Distance unavailable')
})

test('requires explicit complete inventory and actual empty results to confirm no matches', () => {
    const cases = [
        [{ nearby_consumers: [] }, 'unknown', false],
        [{ consumer_inventory_status: 'unavailable', nearby_consumers: [] }, 'unavailable', false],
        [{ consumer_inventory_status: 'incomplete', nearby_consumers: [] }, 'incomplete', false],
        [{ consumer_inventory_status: 'complete', nearby_consumers: [] }, 'complete', true],
        [{ consumer_inventory_status: 'complete' }, 'complete', false],
        [{ consumer_inventory_status: 'complete', nearby_consumers: [null] }, 'complete', false],
        [{ consumer_inventory_status: 'complete', nearby_consumers: [], coordinates: null }, 'complete', false],
    ]
    for (const [input, status, empty] of cases) {
        const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility(input)] })
        assert.equal(facility.matching.inventoryStatus, status)
        assert.equal(facility.matching.confirmedEmpty, empty)
    }
})

test('keeps zero scores and does not infer coverage from ranking reasons', () => {
    const reasons = ['No potential consumers found in a complete inventory.']
    const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility({
        nearby_consumers: [], ranking: { opportunity_score: 0, confidence_score: 0, reasons },
    })] })

    assert.equal(facility.matching.opportunityScore, 0)
    assert.equal(facility.matching.confidenceScore, 0)
    assert.deepEqual(facility.matching.reasons, reasons)
    assert.equal(facility.matching.inventoryStatus, 'unknown')
    assert.equal(facility.matching.confirmedEmpty, false)
})

test('keeps legitimate consumer details when optional data is missing or invalid', () => {
    const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility({
        coordinates: { latitude: 95, longitude: 0 },
        ranking: { opportunity_score: 101, confidence_score: null },
        nearby_consumers: [
            fictionalConsumer('with-source', 2, { source_name: 'Fixture source', source_url: 'https://example.invalid/fixture' }),
            fictionalConsumer('missing-fields', null, { category: null, coordinates: null, source_url: 'javascript:alert(1)' }),
        ],
    })] })

    assert.equal(facility.position, null)
    assert.equal(facility.matching.opportunityScore, null)
    assert.equal(facility.matching.confidenceScore, null)
    assert.equal(facility.matching.consumers[0].sourceName, 'Fixture source')
    assert.equal(facility.matching.consumers[0].sourceUrl, 'https://example.invalid/fixture')
    assert.equal(facility.matching.consumers[1].category, null)
    assert.equal(facility.matching.consumers[1].position, null)
    assert.equal(facility.matching.consumers[1].sourceUrl, null)
})

test('rejects a malformed facility payload and accepts an empty facility list', () => {
    assert.throws(() => adaptFacilitiesResponse({ facilities: null }), /Invalid facilities response/)
    assert.throws(() => adaptFacilitiesResponse({ facilities: [{}] }), /Invalid facility record/)
    assert.deepEqual(adaptFacilitiesResponse({ facilities: [] }), [])
})

test('preserves RH-11 site verification and notes independently of coverage', () => {
    const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility({
        consumer_inventory_status: 'incomplete',
        nearby_consumers: [
            fictionalConsumer('tagged', 2, { certainty: 'osm_tagged', notes: 'Location checked visually.' }),
            fictionalConsumer('verified', 4, { certainty: 'confirmed' }),
            fictionalConsumer('unknown', 6, { certainty: 'unsupported' }),
        ],
    })] })
    const [tagged, verified, unknown] = facility.matching.consumers

    assert.equal(facility.matching.inventoryStatus, 'incomplete')
    assert.equal(tagged.notes, 'Location checked visually.')
    assert.equal(formatConsumerCertainty(tagged.certainty), 'OpenStreetMap-tagged candidate')
    assert.equal(formatConsumerCertainty(verified.certainty), 'Site verified by public source')
    assert.equal(formatConsumerCertainty(unknown.certainty), 'Site verification unavailable')
    assert.equal(formatConsumerCategory('drying'), 'Possible drying')
})

test('renders valid consumer sources in new tabs and unavailable sources as text', async (t) => {
    const server = await createServer({
        root: fileURLToPath(new URL('..', import.meta.url)),
        configFile: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, hmr: false, watch: null },
    })
    t.after(() => server.close())
    // RH-51: consumer sources are shown in the consumer's details (HeatSourcePanel).
    const { default: HeatSourcePanel } = await server.ssrLoadModule('/src/components/HeatSourcePanel.tsx')
    const [facility] = adaptFacilitiesResponse({ facilities: [fictionalFacility({
        nearby_consumers: [
            fictionalConsumer('default', 1, { source_url: 'https://example.invalid/source' }),
            fictionalConsumer('named', 2, { source_url: 'http://example.invalid/reference', source_name: 'Named source' }),
            fictionalConsumer('missing', 3, { source_url: null }),
            fictionalConsumer('unsafe', 4, { source_url: 'javascript:alert(1)', source_name: 'Unsafe source' }),
            fictionalConsumer('malformed', 5, { source_url: 'https:///example.invalid', source_name: 'Malformed source' }),
            fictionalConsumer('relative', 6, { source_url: '/reports/1', source_name: 'Relative source' }),
            fictionalConsumer('credentials', 7, { source_url: 'https://example.com@example.invalid', source_name: 'Credentialed source' }),
        ],
    })] })

    const html = facility.matching.consumers.map((consumer) => renderToStaticMarkup(createElement(HeatSourcePanel, {
        consumer, state: { kind: 'loading' }, onSelectFacility: () => {},
    }))).join('')
    assert.deepEqual(html.match(/<a [^>]*>[^<]*<\/a>/g), [
        '<a href="https://example.invalid/source" target="_blank" rel="noopener noreferrer">Consumer source</a>',
        '<a href="http://example.invalid/reference" target="_blank" rel="noopener noreferrer">Named source</a>',
    ])
    for (const label of ['Source unavailable', 'Unsafe source', 'Malformed source', 'Relative source', 'Credentialed source']) {
        assert.ok(html.includes(`<span>${label}</span>`))
    }
})
