
var ids = [
    'osm_way_1351006011', 'osm_way_1351645336', 'osm_way_1351645337',
    'osm_way_1351645338', 'osm_way_1353721228', 'osm_way_1353721233',
    'osm_way_1353724726', 'osm_way_1354036397', 'osm_way_1356433764',
    'osm_way_1477201640', 'osm_way_1477201649', 'osm_way_1477201684',
    'osm_way_1489401639', 'osm_way_1489401640', 'osm_way_1489401641',
    'osm_way_219072044', 'osm_way_219072046', 'osm_way_219072049',
    'osm_way_219110515', 'osm_way_219110519', 'osm_way_219154028',
    'osm_way_219383743', 'osm_way_219383745', 'osm_way_222872501',
    'osm_way_481521896', 'osm_way_481521897', 'osm_way_481521899',
    'osm_way_481521900', 'osm_way_481521901', 'osm_way_481521902',
    'osm_way_481521903', 'osm_way_548987020', 'osm_way_660874437',
    'osm_way_770241418', 'osm_way_770241421', 'osm_way_770241422',
    'osm_way_86943620', 'osm_way_86943904', 'osm_way_86944203',
    'osm_way_86944204', 'osm_way_86944280', 'osm_way_86944300',
    'osm_way_86944932', 'osm_way_86949221', 'osm_way_86951790',
    'osm_way_86953064', 'osm_way_86956075', 'osm_way_86962357',
    'osm_way_87324393', 'osm_way_87325127', 'osm_way_87325301',
    'osm_way_87568100', 'osm_way_87569179', 'osm_way_87569991',
    'osm_way_87571296', 'osm_way_87571374', 'osm_way_87571575',
    'osm_way_87572770', 'osm_way_87573263', 'osm_way_87823277',
    'osm_way_87825340', 'osm_way_88002971', 'osm_way_88019890',
    'osm_way_88024375', 'osm_way_922793878', 'osm_way_923053677',
    'osm_way_923053678', 'osm_way_923053679', 'osm_way_931895435',
    'osm_way_932670557', 'osm_way_943775710'
];

var sites = ee.FeatureCollection(
    'projects/capable-range-395611/assets/RH39_Pilot_Land_184'
).filter(
    ee.Filter.inList('cand_id', ids)
);

var start = '2026-04-01';
var end = '2026-11-25';

var minObservations = 3;
var groupThreshold = 0.60;
var builtThreshold = 0.50;

var probabilityBands = [
    'water',
    'trees',
    'grass',
    'flooded_vegetation',
    'crops',
    'shrub_and_scrub',
    'built',
    'bare',
    'snow_and_ice'
];

var dw = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
    .filterBounds(sites.geometry())
    .filterDate(start, end);

var observations = dw.select('label')
    .count()
    .unmask(0, false);

var meanProbabilities = dw.select(
    probabilityBands
).mean();

var observed = observations.gte(minObservations);

var openProbability = meanProbabilities
    .select(['crops', 'grass', 'bare'])
    .reduce(ee.Reducer.sum());

var otherProbability = meanProbabilities
    .select([
        'water',
        'trees',
        'flooded_vegetation',
        'shrub_and_scrub',
        'built',
        'snow_and_ice'
    ])
    .reduce(ee.Reducer.sum());

var openLand = observed.and(
    openProbability.gte(groupThreshold).unmask(0, false)
);

var otherLand = observed.and(
    otherProbability.gte(groupThreshold).unmask(0, false)
);

var uncertain = observed
    .and(openLand.not())
    .and(otherLand.not());

var insufficient = observed.not();

var builtSignal = observed.and(
    meanProbabilities.select('built')
        .gte(builtThreshold)
        .unmask(0, false)
);

var oldConfidence = meanProbabilities.reduce(
    ee.Reducer.max()
);

var oldValid = observed.and(
    oldConfidence.gte(groupThreshold).unmask(0, false)
);

var area = ee.Image.pixelArea().divide(10000);

function areaBand(mask, name) {
    return mask
        .unmask(0, false)
        .multiply(area)
        .rename(name);
}

var metrics = ee.Image.cat([
    area.rename('total_ha'),
    areaBand(observed, 'observed_ha'),
    areaBand(openLand, 'open_ha'),
    areaBand(otherLand, 'other_ha'),
    areaBand(uncertain, 'uncertain_ha'),
    areaBand(insufficient, 'insufficient_ha'),
    areaBand(builtSignal, 'built_signal_ha'),
    areaBand(oldValid, 'old_valid_ha')
]);

var results = metrics.reduceRegions({
    collection: sites,
    reducer: ee.Reducer.sum(),
    scale: 10,
    crs: 'EPSG:32635',
    tileScale: 8,
    maxPixelsPerRegion: 100000000
}).map(function (f) {

    var total = ee.Number(f.get('total_ha'));
    var observedArea = ee.Number(f.get('observed_ha'));

    var openArea = ee.Number(f.get('open_ha'));
    var otherArea = ee.Number(f.get('other_ha'));

    var groupedArea = openArea.add(otherArea);

    function pct(value) {
        return ee.Number(value)
            .divide(total.max(0.000001))
            .multiply(100);
    }

    var openPct = pct(openArea);
    var groupedCoverage = pct(groupedArea);
    var builtPct = pct(f.get('built_signal_ha'));

    var pass = total.gt(0)
        .and(openPct.gte(70))
        .and(groupedCoverage.gte(70))
        .and(builtPct.lte(5));

    var status = ee.Algorithms.If(
        pass,
        'dynamicworld_preliminary_pass',
        'dynamicworld_review_required'
    );

    return f.set({
        candidate_id: f.get('cand_id'),

        observation_coverage_pct: pct(observedArea),

        open_pct: openPct,

        open_observed_pct: ee.Algorithms.If(
            observedArea.gt(0),
            openArea.divide(
                observedArea.max(0.000001)
            ).multiply(100),
            null
        ),

        other_pct: pct(otherArea),

        uncertain_pct: pct(f.get('uncertain_ha')),

        insufficient_pct: pct(f.get('insufficient_ha')),

        built_signal_pct: builtPct,

        old_coverage_pct: pct(f.get('old_valid_ha')),

        new_coverage_pct: groupedCoverage,

        dw_screening_pass: pass.int(),
        dw_screening_status: status,

        dw_min_open_pct: 70,
        dw_min_grouped_coverage_pct: 70,
        dw_max_built_signal_pct: 5,

        dw_start: start,
        dw_end_exclusive: end,

        dw_min_observations: minObservations,

        dw_group_probability_threshold: groupThreshold,

        dw_built_probability_threshold: builtThreshold,

        dw_method: 'Grouped mean probabilities V2',

        dw_source: 'GOOGLE/DYNAMICWORLD/V1',

        dw_license: 'CC BY 4.0',

        dw_attribution: 'Dynamic World, Google and World Resources Institute; contains modified Copernicus Sentinel data (2026)'
    });
});

var shortlist = results.filter(
    ee.Filter.eq('dw_screening_pass', 1)
);

var reviewRequired = results.filter(
    ee.Filter.eq('dw_screening_pass', 0)
);

print('Expected candidates', ids.length);

print('Selected candidates', sites.size());

print('Dynamic World images', dw.size());

print('Dynamic World results', results.size());

print(
    'Status counts',
    results.aggregate_histogram('dw_screening_status')
);

print(
    'Mean observation coverage (%)',
    results.aggregate_mean('observation_coverage_pct')
);

print(
    'Mean old classification coverage (%)',
    results.aggregate_mean('old_coverage_pct')
);

print(
    'Mean grouped classification coverage (%)',
    results.aggregate_mean('new_coverage_pct')
);

print(
    'Dynamic World shortlist',
    shortlist.size()
);

print(
    'Additional review required',
    reviewRequired.size()
);

Map.centerObject(sites, 10);

Map.addLayer(
    openLand.selfMask().clipToCollection(sites),
    { palette: ['00a651'] },
    'Dynamic World open land',
    false
);

Map.addLayer(
    builtSignal.selfMask().clipToCollection(sites),
    { palette: ['ff0000'] },
    'Dynamic World built signal',
    false
);

Map.addLayer(
    sites.style({
        color: '808080',
        fillColor: '00000000',
        width: 1
    }),
    {},
    'All 71 WorldCover candidates'
);

Map.addLayer(
    reviewRequired.style({
        color: 'ffa500',
        fillColor: 'ffa50022',
        width: 2
    }),
    {},
    'Additional review required'
);

Map.addLayer(
    shortlist.style({
        color: '00a651',
        fillColor: '00a65122',
        width: 2
    }),
    {},
    'Dynamic World shortlist'
);

var fields = [
    'candidate_id',
    'area_ha',
    'landuse',
    'total_ha',
    'observed_ha',
    'open_ha',
    'other_ha',
    'uncertain_ha',
    'insufficient_ha',
    'built_signal_ha',
    'old_valid_ha',
    'observation_coverage_pct',
    'open_pct',
    'open_observed_pct',
    'other_pct',
    'uncertain_pct',
    'insufficient_pct',
    'built_signal_pct',
    'old_coverage_pct',
    'new_coverage_pct',
    'dw_screening_pass',
    'dw_screening_status',
    'dw_min_open_pct',
    'dw_min_grouped_coverage_pct',
    'dw_max_built_signal_pct',
    'dw_start',
    'dw_end_exclusive',
    'dw_min_observations',
    'dw_group_probability_threshold',
    'dw_built_probability_threshold',
    'dw_method',
    'dw_source',
    'dw_license',
    'dw_attribution'
];

Export.table.toDrive({
    collection: results,
    description: 'RH39_Pilot_DynamicWorld_V2_71_Results',
    fileFormat: 'CSV',
    selectors: fields
});
