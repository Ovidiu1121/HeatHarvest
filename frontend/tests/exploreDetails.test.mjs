import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'
import { adaptFacilitiesResponse } from '../src/consumerMatching.ts'
import { siteFilterActiveCount } from '../src/exploreList.ts'

// RH-51: the detail views of the Explore panel. Fictional data only.
async function withModules(run) {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        const { render } = await server.ssrLoadModule('/tests/ssrRender.ts')
        const PlantDetails = (await server.ssrLoadModule('/src/components/PlantDetails.tsx')).default
        const DevelopmentSitePanel = (await server.ssrLoadModule('/src/components/DevelopmentSitePanel.tsx')).default
        const HeatSourcePanel = (await server.ssrLoadModule('/src/components/HeatSourcePanel.tsx')).default
        await run({ render, PlantDetails, DevelopmentSitePanel, HeatSourcePanel })
    } finally {
        await server.close()
    }
}

const [facility] = adaptFacilitiesResponse({ facilities: [{
    facility_id: 'fac', name: 'Fictional plant', industrial_sector: 'Fixture sector', operator: 'Fixture operator',
    coordinates: { latitude: 44, longitude: 26 },
    consumer_inventory_status: 'incomplete',
    ranking: { opportunity_score: 76.3, confidence_score: null, reasons: ['Fixture reason.'] },
    public_industrial_data: { reported_electricity_mwh_per_year: 100, reported_heat_mwh_per_year: null, report_year: 2022 },
    satellite_analysis: { valid_observations: 3, data_confidence: 'low', quality_notes: ['Fixture note.'] },
    nearby_consumers: [],
}] })

const noop = () => {}
const details = (tab) => ({ facility, tab, onTab: noop, onOpenThermalEvidence: noop, apiUrl: 'http://api.test' })

test('plant details: each tab shows only its own part', async () => {
    await withModules(({ render, PlantDetails }) => {
        const overview = render(PlantDetails, details('overview'))
        assert.match(overview, /role="tablist"[^>]*aria-label="Facility details sections"/)
        assert.match(overview, /aria-selected="true"[^>]*>Overview</)
        assert.match(overview, /Fixture operator/)
        assert.match(overview, /aria-label="Consumer matches for Fictional plant"/)
        assert.match(overview, />See Thermal Evidence</)
        assert.doesNotMatch(overview, /Reported energy information|Download report/)

        const evidence = render(PlantDetails, details('evidence'))
        assert.match(evidence, /Reported energy information/)
        assert.match(evidence, /Satellite evidence/)
        assert.match(evidence, /Public sources/)
        assert.doesNotMatch(evidence, /Consumer matches for|Fixture operator/)

        const report = render(PlantDetails, details('report'))
        assert.match(report, /Opportunity report/)
        assert.doesNotMatch(report, /Reported energy information/)
    })
})

const site = {
    type: 'Feature', geometry: { type: 'Polygon', coordinates: [] },
    properties: {
        candidate_id: 'site_1', area_ha: 11.5, land_use: 'farmland', status: 'priority',
        final_preliminary_tier: 'priority_recent_visual_review',
        screening: {
            worldcover_status: 'passed', dynamic_world_status: 'passed', road_status: 'passed', road_access_status: 'passed',
            terrain_status: 'passed', flood_status: 'passed', flood_hazard_status: null, infrastructure_status: 'passed',
            hydrography_status: 'passed', worldcover_crop_pct: 80, worldcover_grass_pct: 10, worldcover_bare_pct: 0,
            area_at_or_below_5_deg_pct: 99, flood_nodata_pct: 0, road_distance_m: 120, mean_slope_deg: 1,
            protected_areas_passed: true, protected_area_overlap_ha: 0, flood_return_period_years: 100, electrical_network: 'not_evaluated',
        },
        visual_review_status: 'reviewed', current_visual_review: null, historical_review: null,
        review_reasons: ['fixture_reason'], associations: [{ facility_id: 'fac', distance_km: 0.8 }],
        final_clearance_status: 'not_assessed_no_legal_engineering_or_flood_clearance',
    },
}

test('site details: associated facilities open, screening folded, caveat always shown', async () => {
    await withModules(({ render, DevelopmentSitePanel }) => {
        const html = render(DevelopmentSitePanel, { site, facilities: [facility], onSelectFacility: noop })
        assert.match(html, /class="row-badge priority"/)
        assert.match(html, /<button[^>]*class="heat-source-select"[^>]*>Fictional plant<\/button>/)
        for (const title of ['Automated screening', 'Visual verification', 'Review reasons']) {
            assert.match(html, new RegExp(`aria-expanded="false"[^>]*>.*?${title}`))
        }
        assert.match(html, /Preliminary geographic opportunity\. Legal, engineering and flood clearance are unassessed\./)
    })
})

test('consumer details: site notes are folded', async () => {
    await withModules(({ render, HeatSourcePanel }) => {
        const consumer = { id: 'c', name: 'Fictional greenhouse', category: 'greenhouse', position: [44, 26], distanceKm: null,
            sourceUrl: null, sourceName: null, certainty: 'osm_tagged', notes: 'Fixture site note.' }
        const html = render(HeatSourcePanel, { consumer, state: { kind: 'loading' }, onSelectFacility: noop })
        assert.match(html, /aria-expanded="false"[^>]*>.*?Site notes/)
        assert.match(html, /Fixture site note\./)
    })
})

test('site filters count the fields that differ from the defaults', () => {
    const defaults = { radiusKm: 10, screening: 'priority', minArea: '', maxArea: '' }
    assert.equal(siteFilterActiveCount(defaults, 10, true), 0)
    assert.equal(siteFilterActiveCount({ ...defaults, screening: 'review', minArea: '5' }, 10, true), 2)
    assert.equal(siteFilterActiveCount({ ...defaults, radiusKm: 3 }, 10, true), 1)
    // The radius only counts around a selected facility.
    assert.equal(siteFilterActiveCount({ ...defaults, radiusKm: 3 }, 10, false), 0)
    assert.equal(siteFilterActiveCount({ ...defaults, maxArea: '  ' }, 10, true), 0)
})
