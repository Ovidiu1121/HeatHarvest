import assert from 'node:assert/strict'
import test from 'node:test'
import {
    consumerGroupHeader,
    matchesName,
    resolvePanelView,
    siteDistanceKm,
    siteRowLabel,
    siteSearchText,
    sortSitesForFacility,
    VIEW_DEPTH,
} from '../src/exploreList.ts'

// Fictional development sites, used only to test the panel lists.
function site(id, { landUse = 'farmland', area = 11.4734, associations = [] } = {}) {
    return {
        type: 'Feature',
        geometry: { type: 'Polygon', coordinates: [] },
        properties: { candidate_id: id, land_use: landUse, area_ha: area, associations },
    }
}

test('site rows read as land use and area, with missing parts named', () => {
    assert.equal(siteRowLabel(site('a')), 'Farmland · 11.5 ha')
    assert.equal(siteRowLabel(site('b', { landUse: 'brownfield_land', area: 3 })), 'Brownfield land · 3 ha')
    assert.equal(siteRowLabel(site('c', { landUse: null, area: null })), 'Land use unavailable · Area unavailable')
    assert.equal(siteSearchText(site('osm_way_42')), 'Farmland · 11.5 ha osm_way_42')
})

test('the find box matches names case-insensitively, without regular expressions', () => {
    assert.equal(matchesName('Spitalul Județean', '  județ '), true)
    assert.equal(matchesName('a(b', '('), true)
    assert.equal(matchesName('Vega Refinery', '.*'), false)
    assert.equal(matchesName('x', 'y'), false)
    assert.equal(matchesName('anything', ''), true)
    assert.equal(matchesName('anything', '   '), true)
})

test('sites near a facility are sorted by distance, unknown distances last', () => {
    const near = site('near', { associations: [{ facility_id: 'fac', distance_km: 0.4 }] })
    const far = site('far', { associations: [{ facility_id: 'fac', distance_km: 3.2 }, { facility_id: 'other', distance_km: 0.1 }] })
    const none = site('none', { associations: [{ facility_id: 'other', distance_km: 0.2 }] })
    const unknown = { ...site('unknown'), properties: { ...site('unknown').properties, associations: null } }
    const input = [none, far, unknown, near]
    assert.deepEqual(sortSitesForFacility(input, 'fac').map((item) => item.properties.candidate_id), ['near', 'far', 'none', 'unknown'])
    assert.deepEqual(input.map((item) => item.properties.candidate_id), ['none', 'far', 'unknown', 'near'])
    assert.equal(siteDistanceKm(far, 'fac'), 3.2)
    assert.equal(siteDistanceKm(none, 'fac'), null)
    assert.equal(siteDistanceKm(unknown, 'fac'), null)
})

test('the panel shows the most specific selection', () => {
    const none = { point: false, consumer: false, site: false, plantSelected: false, plantDetailsOpen: false }
    assert.equal(resolvePanelView(none), 'home')
    assert.equal(resolvePanelView({ ...none, plantSelected: true }), 'home')
    assert.equal(resolvePanelView({ ...none, plantSelected: true, plantDetailsOpen: true }), 'plant')
    assert.equal(resolvePanelView({ ...none, plantDetailsOpen: true }), 'home')
    assert.equal(resolvePanelView({ ...none, site: true, plantSelected: true, plantDetailsOpen: true }), 'site')
    assert.equal(resolvePanelView({ ...none, site: true, consumer: true }), 'consumer')
    assert.equal(resolvePanelView({ point: true, consumer: true, site: true, plantSelected: true, plantDetailsOpen: true }), 'point')
    assert.deepEqual(VIEW_DEPTH, { home: 0, plant: 1, site: 2, consumer: 2, point: 2 })
})

test('the consumer group header shows how many are left after filtering', () => {
    assert.equal(consumerGroupHeader(3, null, false), 'Consumers (3)')
    assert.equal(consumerGroupHeader(1, 2, true), 'Consumers (1 of 2)')
    assert.equal(consumerGroupHeader(0, null, true), 'Consumers')
})
