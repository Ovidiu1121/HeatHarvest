import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import {
    adaptDevelopmentSites,
    buildDevelopmentSiteQuery,
    DEFAULT_SITE_FILTERS,
    fetchDevelopmentSites,
    formatDevelopmentSiteRadius,
    siteAreaError,
} from '../src/developmentSites.ts'

const contract = JSON.parse(readFileSync(new URL('../../docs/development-sites.openapi.json', import.meta.url), 'utf8'))
const fixture = contract.paths['/development-sites'].get.responses['200'].content['application/json'].examples.synthetic.value

test('reads WGS84 geometry, final status and recorded footprint distance from the contract example', () => {
    const result = adaptDevelopmentSites(fixture)
    assert.deepEqual(result.features[0].geometry, fixture.features[0].geometry)
    assert.equal(result.features[0].properties.status, 'priority')
    assert.equal(result.features[0].properties.associations[0].distance_km, 0.5)
    assert.equal(result.features[0].properties.land_use, null)
    assert.equal(result.max_association_radius_km, 10)
})

test('supports a multipolygon and omits invalid features with an incomplete data state', () => {
    const feature = structuredClone(fixture.features[0])
    feature.geometry = { type: 'MultiPolygon', coordinates: [feature.geometry.coordinates] }
    const invalid = structuredClone(feature)
    invalid.geometry.coordinates[0][0][0][0] = 181
    const inconsistent = structuredClone(feature)
    inconsistent.properties.candidate_id = 'inconsistent'
    inconsistent.properties.final_preliminary_tier = 'visual_review_pending'
    const result = adaptDevelopmentSites({ ...fixture, features: [invalid, inconsistent, feature, feature] })
    assert.equal(result.data_status, 'partial')
    assert.deepEqual(result.features, [feature])
    assert.throws(() => adaptDevelopmentSites({ type: 'FeatureCollection' }))
})

test('only sends radius for a facility and encodes the site filters independently', () => {
    assert.equal(buildDevelopmentSiteQuery('', DEFAULT_SITE_FILTERS).size, 0)
    const filters = { radiusKm: 1.5, minArea: '0', maxArea: '9', screening: 'both' }
    assert.deepEqual([...buildDevelopmentSiteQuery('plo_001', filters)], [
        ['facility_id', 'plo_001'], ['radius_km', '1.5'],
        ['status', 'priority'], ['status', 'review'], ['min_area_ha', '0'], ['max_area_ha', '9'],
    ])
    assert.equal(buildDevelopmentSiteQuery('', filters).has('radius_km'), false)
})

test('displays the same site radius as the query sends at the pilot boundary', () => {
    for (const radiusKm of [0.5, 2.95, 3, 4.4, 6.15, 9.99]) {
        const query = buildDevelopmentSiteQuery('plo_002', { ...DEFAULT_SITE_FILTERS, radiusKm })
        assert.equal(query.get('radius_km'), String(radiusKm))
        assert.equal(formatDevelopmentSiteRadius(radiusKm), `${query.get('radius_km')} km`)
    }
    assert.equal(formatDevelopmentSiteRadius(10), '10 km')
    assert.equal(formatDevelopmentSiteRadius(4.40122086570477), '4.4 km')
    assert.equal(formatDevelopmentSiteRadius(6.15059032332742), '6.15 km')
    assert.equal(buildDevelopmentSiteQuery('plo_002', DEFAULT_SITE_FILTERS).has('radius_km'), false)
})

test('keeps recorded candidate distances at full precision', () => {
    const feature = structuredClone(fixture.features[0])
    feature.properties.associations[0].distance_km = 2.987392
    const result = adaptDevelopmentSites({ ...fixture, features: [feature] })
    assert.equal(result.features[0].properties.associations[0].distance_km, 2.987392)
})

test('validates optional area bounds before sending site filters', () => {
    assert.equal(siteAreaError(DEFAULT_SITE_FILTERS), null)
    assert.equal(siteAreaError({ ...DEFAULT_SITE_FILTERS, minArea: '0', maxArea: '0' }), null)
    assert.match(siteAreaError({ ...DEFAULT_SITE_FILTERS, minArea: '2', maxArea: '1' }), /at least the minimum/)
    assert.match(siteAreaError({ ...DEFAULT_SITE_FILTERS, maxArea: '-1' }), /non-negative area/)
    assert.match(siteAreaError({ ...DEFAULT_SITE_FILTERS, minArea: 'Infinity' }), /non-negative area/)
})

test('fetches the new endpoint and reports an independent failure', async (t) => {
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(fixture))
    await fetchDevelopmentSites('http://api.test', buildDevelopmentSiteQuery('', DEFAULT_SITE_FILTERS))
    assert.equal(fetch.mock.calls[0].arguments[0], 'http://api.test/development-sites')
    fetch.mock.mockImplementation(async () => new Response(null, { status: 503 }))
    await assert.rejects(
        fetchDevelopmentSites('http://api.test', new URLSearchParams()),
        /Development site data is unavailable/,
    )
})
