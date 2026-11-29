import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'
import { adaptFacilitiesResponse } from '../src/consumerMatching.ts'

// RH-51: the results view of the Explore panel (plant card and lists). Fictional data only.
async function withModules(run) {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { render } = await server.ssrLoadModule('/tests/ssrRender.ts')
        const PlantCard = (await server.ssrLoadModule('/src/components/PlantCard.tsx')).default
        const ExploreHome = (await server.ssrLoadModule('/src/components/ExploreHome.tsx')).default
        const { consumerInventoryNotes } = await server.ssrLoadModule('/src/exploreList.ts')
        await run({ render, PlantCard, ExploreHome, consumerInventoryNotes })
    } finally {
        await server.close()
    }
}

function facility(overrides = {}) {
    const [result] = adaptFacilitiesResponse({ facilities: [{
        facility_id: 'fac', name: 'Fictional power plant', industrial_sector: 'Power generation',
        coordinates: { latitude: 44, longitude: 26 },
        consumer_inventory_status: 'incomplete',
        ranking: { opportunity_score: 76.30387, confidence_score: null, reasons: [] },
        public_industrial_data: { reported_electricity_mwh_per_year: 5010000, reported_heat_mwh_per_year: null, report_year: 2022 },
        satellite_analysis: { valid_observations: 142, data_confidence: 'low' },
        nearby_consumers: [{ consumer_id: 'c1', name: 'Fictional hospital', category: 'hospital', coordinates: { latitude: 44, longitude: 26 }, distance_km: 1.2 }],
        ...overrides,
    }] })
    return result
}

const site = (id, landUse, area, distance) => ({
    type: 'Feature', geometry: { type: 'Polygon', coordinates: [] },
    properties: { candidate_id: id, land_use: landUse, area_ha: area, status: id === 'b' ? 'review' : 'priority',
        associations: distance === undefined ? [] : [{ facility_id: 'fac', distance_km: distance }] },
})

const consumer = (id, name, certainty = 'osm_tagged') => ({
    id, name, category: 'greenhouse', position: [44, 26], distanceKm: 2.5, sourceUrl: null, sourceName: null, certainty, notes: null,
})

const noop = () => {}
const homeProps = (overrides = {}) => ({
    plant: null, facilityId: '', query: '', onQuery: noop,
    sites: [site('a', 'farmland', 11.4734, 0.8), site('b', null, null, 2.1)],
    consumers: [consumer('c1', 'Spitalul Județean', 'confirmed'), consumer('c2', 'Unnamed greenhouse'), consumer('c3', 'Ștrand Vest')],
    consumerHeader: 'Consumers (3)', consumerNotes: ['Heat demand and potential connections require separate verification.'],
    onSelectSite: noop, onSelectConsumer: noop, onHover: noop,
    ...overrides,
})

test('plant card: key facts, missing values and the caveat', async () => {
    await withModules(({ render, PlantCard }) => {
        const html = render(PlantCard, { facility: facility(), onDetails: noop, onReport: noop, onClear: noop })
        assert.match(html, /<section[^>]*aria-label="Facility profile for Fictional power plant"/)
        assert.match(html, /<h4>Fictional power plant<\/h4>/)
        assert.match(html, /76\.3 \/ 100/)
        assert.match(html, /142 observations · low confidence/)
        assert.match(html, /5,010,000 MWh\/year electricity/)
        assert.match(html, /Surface temperature is not recoverable heat\. Values are preliminary\./)
        assert.match(html, />Details<\/button>/)
        assert.match(html, />Report<\/button>/)
        assert.match(html, /aria-label="Clear selected facility"/)

        const empty = render(PlantCard, { facility: facility({
            industrial_sector: null, ranking: { opportunity_score: null, confidence_score: null, reasons: [] },
            public_industrial_data: {}, satellite_analysis: { valid_observations: 0, data_confidence: 'unknown' },
        }), onDetails: noop, onReport: noop, onClear: noop })
        assert.match(empty, /Geographic priority<\/dt><dd>Unavailable/)
        assert.match(empty, /No published observations/)
        assert.match(empty, /No reported figures/)
        assert.match(empty, /Sector unavailable/)
    })
})

test('results lists: rows with labels, badges and distances', async () => {
    await withModules(({ render, ExploreHome }) => {
        const html = render(ExploreHome, homeProps({ facilityId: 'fac' }))
        assert.match(html, /Development sites \(2\)/)
        assert.match(html, /Consumers \(3\)/)
        assert.match(html, /<ul[^>]*aria-label="Development sites"/)
        assert.match(html, /<ul[^>]*aria-label="Consumers"/)
        assert.match(html, /Farmland · 11\.5 ha/)
        assert.match(html, /Land use unavailable · Area unavailable/)
        assert.match(html, /class="row-badge priority">Priority/)
        assert.match(html, /class="row-badge review">Review/)
        assert.match(html, /0\.8 km/)
        assert.match(html, /Spitalul Județean/)
        assert.match(html, /class="row-badge verified">Verified/)
        assert.match(html, /Heat demand and potential connections require separate verification\./)
        assert.match(html, /aria-label="Find by name"/)
    })
})

test('results lists: the find box filters rows and says when nothing matches', async () => {
    await withModules(({ render, ExploreHome }) => {
        const filtered = render(ExploreHome, homeProps({ query: 'județ' }))
        assert.match(filtered, /Spitalul Județean/)
        assert.doesNotMatch(filtered, /Unnamed greenhouse|Farmland/)
        assert.match(filtered, /No matches for this name\./)
        const none = render(ExploreHome, homeProps({ query: '(' }))
        assert.equal(none.match(/No matches for this name\./g).length, 2)
    })
})

test('results lists: hidden layers are not rendered, the plant card comes first', async () => {
    await withModules(({ render, ExploreHome }) => {
        const sitesOnly = render(ExploreHome, homeProps({ consumers: null }))
        assert.match(sitesOnly, /Development sites/)
        assert.doesNotMatch(sitesOnly, /Consumers \(/)
        const withPlant = render(ExploreHome, homeProps({ plant: 'PLANT CARD', sites: null }))
        assert.ok(withPlant.indexOf('PLANT CARD') < withPlant.indexOf('Find by name'))
        assert.doesNotMatch(withPlant, /Development sites/)
    })
})

test('consumer group notes keep the inventory sentences', async () => {
    await withModules(({ consumerInventoryNotes }) => {
        assert.deepEqual(consumerInventoryNotes(facility()), [
            'Consumer inventory is incomplete. Results are provisional.',
            'Heat demand and potential connections require separate verification.',
        ])
        assert.deepEqual(consumerInventoryNotes(facility({ nearby_consumers: [] })),
            ['Consumer inventory is incomplete. No matches can be confirmed from the available records.'])
    })
})
