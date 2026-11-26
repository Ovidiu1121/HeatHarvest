import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { adaptFacilitiesResponse } from '../src/consumerMatching.ts'
import {
    activeFilterCount,
    adaptConsumerSearchResponse,
    consumerSearchQuery,
    ConsumerSearchApiError,
    DEFAULT_FILTERS,
    fetchConsumerSearch,
    formatCategoryChip,
    formatCertaintyChip,
    isDefaultFilters,
    toggleValue,
} from '../src/consumerFilters.ts'

// Fictional consumers, used only to test the interface.
const consumer = (id, category, certainty, distance = 1) => ({
    consumer_id: id, name: `Fictional ${id}`, category, certainty,
    coordinates: { latitude: 44, longitude: 26 }, distance_km: distance,
})

const fictionalResponse = (consumers, overrides = {}) => ({
    facility_id: 'fac', radius_km: 10, inventory_status: 'incomplete', total: 3,
    categories: [{ value: 'greenhouse', count: 2 }, { value: 'hospital', count: 1 }],
    certainties: [{ value: 'confirmed', count: 1 }, { value: 'osm_tagged', count: 2 }],
    consumers, notes: ['Verification refers to the site location only; it does not confirm heat demand.'],
    ...overrides,
})

const known = { knownCategories: ['greenhouse', 'hospital', 'pool'], knownCertainties: ['confirmed', 'osm_tagged'] }

test('adapts the consumer search, keeping valid consumers and filter counts', () => {
    const search = adaptConsumerSearchResponse(fictionalResponse([
        consumer('a', 'greenhouse', 'osm_tagged', 0.5),
        { consumer_id: '', name: 'No id' },
        consumer('b', 'hospital', 'confirmed', 2),
    ], { categories: [{ value: 'greenhouse', count: 2 }, { value: '', count: 1 }, { value: 'x', count: -1 }] }))
    assert.deepEqual(search.consumers.map((item) => item.id), ['a', 'b'])
    assert.equal(search.total, 3)
    assert.deepEqual(search.categories, [{ value: 'greenhouse', count: 2 }])
    assert.equal(search.certainties.length, 2)
    assert.match(search.notes[0], /does not confirm heat demand/)
    assert.throws(() => adaptConsumerSearchResponse({}), /Invalid consumer response/)
})

test('default filters show everything and send no filter parameters', () => {
    assert.ok(isDefaultFilters(DEFAULT_FILTERS))
    assert.equal(DEFAULT_FILTERS.radiusKm, 10)
    const { query, nothingSelected } = consumerSearchQuery({ facilityId: 'fac', filters: DEFAULT_FILTERS, ...known })
    assert.equal(query.toString(), 'facility_id=fac')
    assert.equal(nothingSelected, false)
    assert.equal(consumerSearchQuery({ filters: DEFAULT_FILTERS, ...known }).query.toString(), '')
})

test('switched-off chips become the list of allowed values', () => {
    const filters = { radiusKm: 3.5, hiddenCategories: ['hospital'], hiddenCertainties: ['osm_tagged'] }
    assert.ok(!isDefaultFilters(filters))
    const { query } = consumerSearchQuery({ facilityId: 'fac', filters, ...known })
    assert.equal(query.get('radius_km'), '3.5')
    assert.deepEqual(query.getAll('category'), ['greenhouse', 'pool'])
    assert.deepEqual(query.getAll('certainty'), ['confirmed'])
    // Without a facility the radius does not apply.
    assert.equal(consumerSearchQuery({ filters, ...known }).query.get('radius_km'), null)
})

test('switching off every value of a filter matches nothing but still loads the counts', async (t) => {
    const filters = { ...DEFAULT_FILTERS, hiddenCategories: ['greenhouse', 'hospital', 'pool'] }
    const { query, nothingSelected } = consumerSearchQuery({ facilityId: 'fac', filters, ...known })
    assert.ok(nothingSelected)
    assert.deepEqual(query.getAll('category'), [])

    t.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify(fictionalResponse([consumer('a', 'greenhouse', 'confirmed')]))))
    const search = await fetchConsumerSearch('http://api.test', { facilityId: 'fac', filters, ...known })
    assert.deepEqual(search.consumers, [])
    assert.equal(search.total, 3)
    assert.equal(search.categories.length, 2)
})

test('requests /consumers and reports API errors', async (t) => {
    const calls = []
    t.mock.method(globalThis, 'fetch', async (url) => {
        calls.push(url)
        return new Response(JSON.stringify(fictionalResponse([consumer('a', 'greenhouse', 'confirmed')])))
    })
    const filters = { radiusKm: 2, hiddenCategories: ['pool'], hiddenCertainties: [] }
    const search = await fetchConsumerSearch('http://api.test', { facilityId: 'plo_001', filters, ...known })
    assert.equal(calls[0], 'http://api.test/consumers?facility_id=plo_001&radius_km=2&category=greenhouse&category=hospital')
    assert.equal(search.consumers[0].id, 'a')
    await fetchConsumerSearch('http://api.test', { filters: DEFAULT_FILTERS, knownCategories: [], knownCertainties: [] })
    assert.equal(calls[1], 'http://api.test/consumers')

    t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 500 }))
    await assert.rejects(fetchConsumerSearch('http://api.test', { filters, ...known }), ConsumerSearchApiError)
    t.mock.method(globalThis, 'fetch', async () => new Response('not json'))
    await assert.rejects(fetchConsumerSearch('http://api.test', { filters, ...known }), /Could not load the filtered consumers/)
    t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('offline') })
    await assert.rejects(fetchConsumerSearch('http://api.test', { filters, ...known }), /Could not reach/)
})

test('counts the active filters for the Filters button', () => {
    assert.equal(activeFilterCount(DEFAULT_FILTERS), 0)
    assert.equal(activeFilterCount({ radiusKm: 4, hiddenCategories: ['a', 'b'], hiddenCertainties: ['unknown'] }), 4)
})

test('toggles chips and labels them in plain words', () => {
    assert.deepEqual(toggleValue(['a'], 'b'), ['a', 'b'])
    assert.deepEqual(toggleValue(['a', 'b'], 'a'), ['b'])
    assert.equal(formatCategoryChip('swimming_pool'), 'Swimming pool')
    assert.equal(formatCategoryChip('drying'), 'Possible drying')
    assert.equal(formatCertaintyChip('confirmed'), 'Verified site')
    assert.equal(formatCertaintyChip('osm_tagged'), 'OpenStreetMap only')
    assert.equal(formatCertaintyChip('unknown'), 'Not stated')
})

test('renders the filter bar and the filtered consumer panel', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { default: ConsumerFilterBar } = await server.ssrLoadModule('/src/components/ConsumerFilterBar.tsx')
        const { default: ConsumerMatchPanel } = await server.ssrLoadModule('/src/components/ConsumerMatchPanel.tsx')

        const bar = (filters, extra = {}) => renderToStaticMarkup(createElement(ConsumerFilterBar, {
            filters, onChange: () => {}, categories: ['greenhouse', 'hospital', 'pool'], certainties: ['confirmed', 'osm_tagged'],
            counts: { categories: [{ value: 'greenhouse', count: 2 }], certainties: [] }, showRadius: true, resultText: '2 of 3 match', ...extra,
        }))
        const html = bar({ radiusKm: 4.5, hiddenCategories: ['hospital'], hiddenCertainties: [] })
        assert.match(html, /aria-pressed="true"[^>]*>Greenhouse<span class="filter-chip-count">2<\/span>/)
        assert.match(html, /aria-pressed="false"[^>]*>Hospital<span class="filter-chip-count">0<\/span>/)
        assert.match(html, /class="filter-chip empty" aria-pressed="true">Pool/)
        assert.match(html, /Search radius: <strong>4.5 km<\/strong>/)
        assert.match(html, /does not confirm heat demand/)
        assert.match(html, /always uses the full 10 km/)
        assert.match(html, /role="status">2 of 3 match/)

        assert.doesNotMatch(html, /<button[^>]*disabled[^>]*>Reset filters/)
        assert.match(bar(DEFAULT_FILTERS), /<button[^>]*disabled[^>]*>Reset filters/)
        assert.doesNotMatch(bar(DEFAULT_FILTERS, { showRadius: false }), /Search radius/)
        assert.match(bar(DEFAULT_FILTERS, { radiusHint: 'Facilities are searched within this distance.' }),
            /Facilities are searched within this distance\./)

        const [facility] = adaptFacilitiesResponse({ facilities: [{
            facility_id: 'fac', name: 'Fictional facility', coordinates: { latitude: 44, longitude: 26 },
            consumer_inventory_status: 'incomplete',
            ranking: { opportunity_score: 90, confidence_score: null, reasons: [] },
            nearby_consumers: [consumer('a', 'greenhouse', 'confirmed', 1), consumer('b', 'hospital', 'osm_tagged', 2)],
        }] })
        const panel = (filtered) => renderToStaticMarkup(createElement(ConsumerMatchPanel, { facility, filtered }))
        assert.match(panel(null), /Potential heat consumers \(2\)/)
        const narrowed = panel({ consumers: facility.matching.consumers.slice(0, 1), total: 2, updating: false, error: null })
        assert.match(narrowed, /Potential heat consumers \(1 of 2 shown\)/)
        assert.match(narrowed, /90 \/ 100/)
        assert.doesNotMatch(narrowed, /Fictional b/)
        assert.match(panel({ consumers: [], total: 2, updating: false, error: null }), /No consumers match the current filters/)
        assert.match(panel({ consumers: [], total: null, updating: true, error: null }), /role="status">Updating/)
        assert.match(panel({ consumers: [], total: null, updating: false, error: 'Could not load the filtered consumers.' }), /role="alert"/)
    } finally {
        await server.close()
    }
})
