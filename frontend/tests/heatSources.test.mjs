import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'
import { adaptFacilitiesResponse } from '../src/consumerMatching.ts'
import { adaptHeatSourcesResponse, allConsumers, fetchHeatSources, formatThermalStatus, HeatSourceApiError } from '../src/heatSources.ts'

// Fictional facilities and consumers, used only to test the interface.
function fictionalSource(id, distance, overrides = {}) {
    return {
        facility_id: id,
        name: `Fictional facility ${id}`,
        industrial_sector: 'Fixture sector',
        operator: 'Fixture operator',
        coordinates: { latitude: 44, longitude: 26 },
        distance_km: distance,
        public_industrial_data: { reported_electricity_mwh_per_year: null, reported_heat_mwh_per_year: null, report_year: null },
        thermal_evidence: { published: false, valid_observations: 0, data_confidence: 'unknown', mean_anomaly_c: null, anomaly_frequency: null },
        ...overrides,
    }
}

const fictionalResponse = (sources, notes = ['Potential heat sources only.']) => ({
    location: { latitude: 44, longitude: 26 }, radius_km: 10, heat_sources: sources, notes,
})

test('keeps valid heat sources, nearest first', () => {
    const search = adaptHeatSourcesResponse(fictionalResponse([
        fictionalSource('far', 7.5),
        fictionalSource('near', 1.25, {
            public_industrial_data: { reported_electricity_mwh_per_year: 5010000, reported_heat_mwh_per_year: null, report_year: 2022 },
            thermal_evidence: { published: true, valid_observations: 147, data_confidence: 'low', mean_anomaly_c: 0.3, anomaly_frequency: 0.2 },
        }),
        fictionalSource('', 2),
        fictionalSource('no-distance', null),
    ]))
    assert.deepEqual(search.sources.map((source) => source.id), ['near', 'far'])
    assert.deepEqual(search.sources[0].reported, { electricityMwhYear: 5010000, heatMwhYear: null, reportYear: 2022 })
    assert.deepEqual(search.sources[0].thermal, { published: true, validObservations: 147, dataConfidence: 'low' })
    assert.deepEqual(search.sources[1].thermal, { published: false, validObservations: 0, dataConfidence: null })
    assert.deepEqual(search.notes, ['Potential heat sources only.'])
    assert.throws(() => adaptHeatSourcesResponse({ heat_sources: 'none' }), /Invalid heat source response/)
})

test('requests /heat-sources with the consumer location and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url) => {
        calls.push(url)
        return new Response(JSON.stringify(fictionalResponse([fictionalSource('near', 1)])), { status: 200 })
    })
    const search = await fetchHeatSources('http://api.test', [44.5, 26.25])
    assert.equal(calls[0], 'http://api.test/heat-sources?latitude=44.5&longitude=26.25')
    assert.equal(search.sources[0].id, 'near')

    await fetchHeatSources('http://api.test', [44.5, 26.25], undefined, 3.5)
    assert.equal(calls[1], 'http://api.test/heat-sources?latitude=44.5&longitude=26.25&radius_km=3.5')

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 422 }))
    await assert.rejects(fetchHeatSources('http://api.test', [44, 26]), HeatSourceApiError)
    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 500 }))
    await assert.rejects(fetchHeatSources('http://api.test', [44, 26]), /Could not load nearby/)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchHeatSources('http://api.test', [44, 26]), /Could not reach/)
})

test('lists every matched consumer once, by name, without facility-specific distances', () => {
    const consumer = (id, name, distance) => ({
        consumer_id: id, name, category: 'greenhouse', coordinates: { latitude: 44, longitude: 26 }, distance_km: distance,
    })
    const facilities = adaptFacilitiesResponse({ facilities: [
        { facility_id: 'one', name: 'Fictional one', coordinates: { latitude: 44, longitude: 26 },
            nearby_consumers: [consumer('b', 'Beta greenhouse', 2), consumer('a', 'Alpha greenhouse', 3)] },
        { facility_id: 'two', name: 'Fictional two', coordinates: { latitude: 44, longitude: 26 },
            nearby_consumers: [consumer('a', 'Alpha greenhouse', 5), consumer('c', 'Gamma greenhouse', 1)] },
    ] })
    const consumers = allConsumers(facilities)
    assert.deepEqual(consumers.map((item) => item.id), ['a', 'b', 'c'])
    assert.ok(consumers.every((item) => item.distanceKm === null))
})

test('describes thermal evidence without implying recoverable heat', () => {
    assert.equal(formatThermalStatus({ published: true, validObservations: 1470, dataConfidence: 'low' }),
        '1,470 usable satellite observations, low data confidence')
    assert.equal(formatThermalStatus({ published: false, validObservations: 0, dataConfidence: null }),
        'No published satellite observations')
})

test('shows the heat sources, empty results and errors in the side panel', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { default: HeatSourcePanel } = await server.ssrLoadModule('/src/components/HeatSourcePanel.tsx')
        // Rendered through Vite with the panel, so its folding sections (hooks) share one copy of React.
        const { render: renderPanel } = await server.ssrLoadModule('/tests/ssrRender.ts')
        const consumer = {
            id: 'fixture-consumer', name: 'Fictional greenhouse', category: 'greenhouse', position: [44, 26],
            distanceKm: null, sourceUrl: null, sourceName: null, certainty: 'osm_tagged', notes: null,
        }
        const render = (state) => renderPanel(HeatSourcePanel, { consumer, state, onSelectFacility: () => {} })

        const search = adaptHeatSourcesResponse(fictionalResponse([fictionalSource('near', 1.23456)]))
        const html = render({ kind: 'result', search })
        // RH-51: the region name and title come from the Explore panel view (see e2e/explore-layout.spec.ts).
        assert.match(html, /class="heat-source-panel"/)
        assert.match(html, /Potential heat sources within 10 km \(1\)/)
        assert.match(html, /<button[^>]*>Fictional facility near<\/button>/)
        assert.match(html, /1\.235 km straight-line distance/)
        assert.match(html, /Fixture operator · Fixture sector/)
        assert.match(html, /Potential heat sources only\./)

        const empty = render({ kind: 'result', search: adaptHeatSourcesResponse(fictionalResponse([])) })
        assert.match(empty, /No industrial facilities in the pilot data are within 10 km/)
        assert.match(render({ kind: 'error', message: 'Could not load nearby industrial facilities.' }), /role="alert"/)
        assert.match(render({ kind: 'loading' }), /role="status"/)

        // RH-45: a narrower radius from the map filters is shown in the heading and the empty message.
        const narrow = (state) => renderPanel(HeatSourcePanel, { consumer, state, radiusKm: 2.5, onSelectFacility: () => {} })
        assert.match(narrow({ kind: 'result', search }), /Potential heat sources within 2\.5 km \(1\)/)
        assert.match(narrow({ kind: 'result', search: adaptHeatSourcesResponse(fictionalResponse([])) }), /are within 2\.5 km of this consumer/)
        const point = renderPanel(HeatSourcePanel, {
            point: [44, 26], state: { kind: 'result', search }, radiusKm: 3, onSelectFacility: () => {},
        })
        assert.match(point, /44\.00000° N, 26\.00000° E/)
        assert.match(point, /Potential heat sources within 3 km \(1\)/)
    } finally {
        await server.close()
    }
})
