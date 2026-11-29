import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { adaptFacilitiesResponse, formatCoordinates, formatReportedEnergy, openStreetMapUrl } from '../src/consumerMatching.ts'

// Fictional records shaped like the API response, used only to test the interface.
function fictionalFacility(overrides = {}) {
    return {
        facility_id: 'fixture-facility',
        name: 'Fictional facility',
        industrial_sector: 'Fixture sector (fixture activity)',
        coordinates: { latitude: 44.5, longitude: 26.25 },
        operator: 'Fixture operator',
        facility_source_url: 'https://fixture.example.org/facility',
        satellite_analysis: {
            sensor: 'Landsat 8/9', start_date: '2023-01-01', end_date: '2024-01-01', valid_observations: 12,
            data_confidence: 'low', quality_notes: ['Fixture note one.', 'Fixture note two.'],
        },
        public_industrial_data: {
            reported_electricity_mwh_per_year: 1234567, reported_heat_mwh_per_year: null,
            report_year: 2020, source_url: 'https://www.example.org/report',
        },
        ...overrides,
    }
}

const adapt = (record) => adaptFacilitiesResponse({ facilities: [record] })[0]

test('maps the reported figures, year, source and satellite status from the API', () => {
    const { profile } = adapt(fictionalFacility())
    assert.deepEqual(profile.reported, {
        electricityMwhYear: 1234567, heatMwhYear: null, reportYear: 2020, sourceUrl: 'https://www.example.org/report',
    })
    assert.equal(profile.satellite.validObservations, 12)
    assert.equal(profile.satellite.startDate, '2023-01-01')
    assert.deepEqual(profile.satellite.qualityNotes, ['Fixture note one.', 'Fixture note two.'])
    assert.equal(profile.operator, 'Fixture operator')
    assert.equal(profile.facilitySourceUrl, 'https://fixture.example.org/facility')
})

test('keeps missing or invalid values empty instead of estimating them', () => {
    const { profile } = adapt(fictionalFacility({
        public_industrial_data: { reported_electricity_mwh_per_year: -5, report_year: 20.5, source_url: 'javascript:alert(1)' },
        satellite_analysis: { valid_observations: 0, data_confidence: 'unknown', start_date: 'soon' },
    }))
    assert.deepEqual(profile.reported, { electricityMwhYear: null, heatMwhYear: null, reportYear: null, sourceUrl: null })
    assert.equal(profile.satellite.validObservations, 0)
    assert.equal(profile.satellite.dataConfidence, null)
    assert.equal(profile.satellite.startDate, null)

    const bare = adapt({ facility_id: 'bare', name: 'Bare fixture' }).profile
    assert.equal(bare.operator, null)
    assert.equal(bare.facilitySourceUrl, null)
    assert.equal(bare.reported.electricityMwhYear, null)
    assert.equal(bare.satellite.validObservations, 0)
})

test('formats units, coordinates and the map link', () => {
    assert.equal(formatReportedEnergy(1234567), '1,234,567 MWh/year')
    assert.equal(formatReportedEnergy(null), 'Not reported in the available public data')
    assert.equal(formatCoordinates([44.5, 26.25]), '44.50000° N, 26.25000° E')
    assert.equal(formatCoordinates(null), 'Coordinates unavailable')
    assert.equal(openStreetMapUrl([44.5, 26.25]), 'https://www.openstreetmap.org/?mlat=44.5&mlon=26.25#map=15/44.5/26.25')
})

test('renders the profile with units, year, sources and limitations', async () => {
    const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'silent' })
    try {
        // RH-51: the profile is split into the Overview and Evidence tabs; both parts are checked together.
        const { FacilityOverviewFields, FacilityEvidenceSection } = await server.ssrLoadModule('/src/components/FacilityProfile.tsx')
        const render = (record) => [FacilityOverviewFields, FacilityEvidenceSection]
            .map((part) => renderToStaticMarkup(createElement(part, { facility: adapt(record) }))).join('')

        const html = render(fictionalFacility())
        assert.match(html, /1,234,567 MWh\/year/)
        assert.match(html, /Reporting year<\/dt><dd>2020/)
        assert.match(html, /Reported heat output<\/dt><dd>Not reported in the available public data/)
        assert.match(html, /not verified recoverable waste heat/)
        assert.match(html, /<a href="https:\/\/www.example.org\/report" target="_blank" rel="noopener noreferrer">example.org<\/a>/)
        assert.match(html, /Operator<\/dt><dd>Fixture operator/)
        assert.match(html, /href="https:\/\/fixture.example.org\/facility" target="_blank" rel="noopener noreferrer">Facility identification \(fixture.example.org\)/)
        assert.match(html, /12 usable observations published/)
        assert.match(html, /Analysis notes \(2\)/)
        assert.match(html, /USGS Landsat Collection 2 Level 2/)

        const empty = render(fictionalFacility({
            public_industrial_data: {}, satellite_analysis: { valid_observations: 0 }, operator: null, facility_source_url: null,
        }))
        assert.match(empty, /No reported energy figures are available/)
        assert.match(empty, /No published observations/)
        assert.match(empty, /Operator<\/dt><dd>Unavailable/)
        assert.doesNotMatch(empty, /Facility identification/)
        assert.doesNotMatch(empty, /MWh\/year/)
        assert.doesNotMatch(empty, /USGS Landsat/)
    } finally {
        await server.close()
    }
})
