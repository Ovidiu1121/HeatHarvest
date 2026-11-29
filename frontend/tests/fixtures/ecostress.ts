// Synthetic RH-31 evidence for UI tests only. All measurements and references are fictional.
export function syntheticEcostress(facilityId: string) {
    const artifact = `data/pilot/evidence/ecostress/${facilityId}.json`
    const cohorts = [
        { time: 'day', start: '2024-05-01', end: '2024-05-31', count: 12, value: 2.4, confidence: 'moderate' },
        { time: 'night', start: '2024-06-02', end: '2024-06-23', count: 7, value: -0.8, confidence: 'low' },
        { time: 'twilight', start: '2024-07-05', end: '2024-07-18', count: 3, value: 0.3, confidence: null },
    ]
    return {
        source_id: 'ecostress', availability: 'incomplete', reason: 'Twilight confidence has not been assessed.',
        approval_ref: 'docs/synthetic-test-approval.md',
        coverage_scope: { description: 'Three synthetic 2024 cohorts.', artifact_ref: artifact },
        records: cohorts.map((cohort) => ({
            evidence_id: `fixture:${cohort.time}`, category: 'thermal', level: 'summary',
            source: {
                id: 'ecostress', name: 'Synthetic ECOSTRESS', product_id: 'ECO_L2T_LSTE.002', product_version: '002',
                url: `https://example.test/${cohort.time}`,
            },
            scope: { kind: 'facility', id: facilityId, nominal_resolution_m: 70, grid_spacing_m: 70 },
            time: { start_date: cohort.start, end_date: cohort.end },
            thermal: { time_class: cohort.time },
            indicator: 'median_of_scene_median_lst_contrasts', value: cohort.value, unit: '°C',
            value_class: 'satellite_derived', availability: 'available', valid_observation_count: cohort.count,
            processing: {
                method_id: 'synthetic', definition: `Median of scene-median contrasts for the ${cohort.time} sample.`,
                reference_area: { definition: 'Synthetic built-up reference.' },
            },
            quality: {
                confidence: cohort.confidence, validation_status: 'provisional',
                limitations: [`Sparse ${cohort.time} sampling in this test period.`],
            },
            provenance: { artifact_ref: artifact, attribution: `Synthetic ${cohort.time} source.` },
            publication_status: 'approved',
        })),
    }
}
