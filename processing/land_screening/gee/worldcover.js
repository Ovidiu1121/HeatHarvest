var landCandidates = ee.FeatureCollection(
    'projects/capable-range-395611/assets/RH39_Pilot_Land_184'
);

var candidates = landCandidates;

var wc = ee.ImageCollection('ESA/WorldCover/v200')
    .first()
    .select('Map');

var ha = ee.Image.pixelArea().divide(10000);

var known = wc.remap(
    [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    0
).unmask(0);

function classArea(code, name) {
    return wc.eq(code)
        .unmask(0)
        .multiply(ha)
        .rename(name);
}

var bands = ha.rename('wc_total_ha')
    .addBands(known.multiply(ha).rename('wc_valid_ha'))
    .addBands(classArea(10, 'wc_tree_ha'))
    .addBands(classArea(20, 'wc_shrub_ha'))
    .addBands(classArea(30, 'wc_grass_ha'))
    .addBands(classArea(40, 'wc_crop_ha'))
    .addBands(classArea(50, 'wc_built_ha'))
    .addBands(classArea(60, 'wc_bare_ha'))
    .addBands(classArea(80, 'wc_water_ha'))
    .addBands(classArea(90, 'wc_wetland_ha'));

var areas = bands.reduceRegions({
    collection: candidates,
    reducer: ee.Reducer.sum(),
    crs: 'EPSG:32635',
    scale: 10,
    tileScale: 8,
    maxPixelsPerRegion: 100000000
});

var results = areas.map(function (f) {

    var total = ee.Number(f.get('wc_total_ha'));
    var valid = ee.Number(f.get('wc_valid_ha'));

    var potential = ee.Number(f.get('wc_crop_ha'))
        .add(ee.Number(f.get('wc_grass_ha')))
        .add(ee.Number(f.get('wc_bare_ha')));

    function pct(x) {
        return ee.Number(x)
            .divide(total.max(1e-12))
            .multiply(100);
    }

    var coverage = pct(valid);
    var potentialPct = pct(potential);
    var builtPct = pct(f.get('wc_built_ha'));

    var pass = total.gt(0)
        .and(coverage.gte(95))
        .and(potentialPct.gte(90))
        .and(builtPct.lte(5));

    var sizePass = ee.Number(f.get('area_ha')).lte(100);

    var status = ee.Algorithms.If(
        coverage.lt(95),
        'insufficient_coverage',

        ee.Algorithms.If(
            pass,

            ee.Algorithms.If(
                sizePass,
                'worldcover_preliminary_shortlist',
                'additional_large_polygon_review'
            ),

            'worldcover_thresholds_not_met'
        )
    );

    return f.set({
        candidate_id: f.get('cand_id'),

        wc_potential_ha: potential,
        wc_potential_pct: potentialPct,
        wc_coverage_pct: coverage,
        wc_built_pct: builtPct,

        wc_tree_pct: pct(f.get('wc_tree_ha')),
        wc_shrub_pct: pct(f.get('wc_shrub_ha')),
        wc_grass_pct: pct(f.get('wc_grass_ha')),
        wc_crop_pct: pct(f.get('wc_crop_ha')),
        wc_bare_pct: pct(f.get('wc_bare_ha')),
        wc_water_pct: pct(f.get('wc_water_ha')),
        wc_wetland_pct: pct(f.get('wc_wetland_ha')),

        wc_screening_pass: pass.int(),
        wc_shortlist_pass: pass.and(sizePass).int(),
        wc_screening_status: status,

        wc_min_potential_pct: 90,
        wc_max_built_pct: 5,
        wc_min_coverage_pct: 95,
        screening_max_area_ha: 100,

        wc_year: 2021,
        wc_source: 'ESA WorldCover v200',
        wc_license: 'CC BY 4.0',
        wc_attribution: 'ESA WorldCover 2021 v200',
        wc_crs: 'EPSG:32635',
        wc_scale_m: 10,
        wc_pct_denominator: 'total rasterized polygon area'
    });
});

var shortlist = results.filter(
    ee.Filter.eq('wc_shortlist_pass', 1)
);

print('Input candidates', candidates.size());

print('WorldCover results', results.size());

print(
    'Status counts',
    results.aggregate_histogram('wc_screening_status')
);

print(
    'WorldCover land-cover criteria passed',
    results.filter(
        ee.Filter.eq('wc_screening_pass', 1)
    ).size()
);

print(
    'Preliminary shortlist (<= 100 ha)',
    shortlist.size()
);

Map.centerObject(candidates, 10);

Map.addLayer(
    wc,
    {},
    'ESA WorldCover 2021',
    false
);

Map.addLayer(
    candidates.style({
        color: '8a8a8a',
        fillColor: '00000000',
        width: 1
    }),
    {},
    'All candidates'
);

Map.addLayer(
    shortlist.style({
        color: '00a651',
        fillColor: '00a65122',
        width: 2
    }),
    {},
    'WorldCover shortlist'
);

var fields = [
    'candidate_id',
    'area_ha',
    'landuse',
    'wc_total_ha',
    'wc_valid_ha',
    'wc_potential_ha',
    'wc_potential_pct',
    'wc_coverage_pct',
    'wc_built_ha',
    'wc_built_pct',
    'wc_tree_ha',
    'wc_tree_pct',
    'wc_shrub_ha',
    'wc_shrub_pct',
    'wc_grass_ha',
    'wc_grass_pct',
    'wc_crop_ha',
    'wc_crop_pct',
    'wc_bare_ha',
    'wc_bare_pct',
    'wc_water_ha',
    'wc_water_pct',
    'wc_wetland_ha',
    'wc_wetland_pct',
    'wc_screening_pass',
    'wc_shortlist_pass',
    'wc_screening_status',
    'wc_min_potential_pct',
    'wc_max_built_pct',
    'wc_min_coverage_pct',
    'screening_max_area_ha',
    'wc_year',
    'wc_source',
    'wc_license',
    'wc_attribution',
    'wc_crs',
    'wc_scale_m',
    'wc_pct_denominator'
];

Export.table.toDrive({
    collection: results,
    description: 'RH39_Pilot_WorldCover_184_Results',
    fileFormat: 'CSV',
    selectors: fields
});