
var ids = [
    'osm_way_87324393',
    'osm_way_87571296',
    'osm_way_87571575',
    'osm_way_87573263',
    'osm_way_548987020',
    'osm_way_922793878',
    'osm_way_923053677',
    'osm_way_923053679',
    'osm_way_932670557',
    'osm_way_1477201640',
    'osm_way_87572770',
    'osm_way_219072044',
    'osm_way_219072049',
    'osm_way_219110515',
    'osm_way_219110519',
    'osm_way_219154028',
    'osm_way_481521896',
    'osm_way_481521899',
    'osm_way_481521901',
    'osm_way_481521902',
    'osm_way_481521903',
    'osm_way_660874437',
    'osm_way_1489401639',
    'osm_way_1489401640',
    'osm_way_86949221',
    'osm_way_86953064',
    'osm_way_219383743',
    'osm_way_1351645337',
    'osm_way_1351645338',
    'osm_way_1354036397',
    'osm_way_1356433764'
];

var sites = ee.FeatureCollection(
    'projects/capable-range-395611/assets/RH39_Pilot_Land_184'
).filter(
    ee.Filter.inList('cand_id', ids)
);

var crs = 'EPSG:32635';
var scale = 30;

var demCollection = ee.ImageCollection(
    'COPERNICUS/DEM/GLO30_2024_1'
).filterBounds(
    sites.geometry().bounds().buffer(1000)
).select('DEM');

var dem = demCollection
    .mosaic()
    .reproject({
        crs: crs,
        scale: scale
    })
    .rename('elevation_m');

var slope = ee.Terrain.slope(dem)
    .rename('slope_deg');

var area = ee.Image.pixelArea()
    .divide(10000);

var valid = dem.mask()
    .and(slope.mask())
    .unmask(0, false);

function areaBand(mask, name) {
    return mask
        .unmask(0, false)
        .multiply(area)
        .rename(name);
}

var areaMetrics = ee.Image.cat([
    area.rename('terrain_total_ha'),

    areaBand(
        valid,
        'terrain_valid_ha'
    ),

    areaBand(
        slope.lte(2).and(valid),
        'slope_le_2_ha'
    ),

    areaBand(
        slope.lte(5).and(valid),
        'slope_le_5_ha'
    ),

    areaBand(
        slope.gt(10).and(valid),
        'slope_gt_10_ha'
    )
]);

var areaResults = areaMetrics.reduceRegions({
    collection: sites,
    reducer: ee.Reducer.sum(),
    crs: crs,
    scale: scale,
    tileScale: 4,
    maxPixelsPerRegion: 100000000
});

var statisticsReducer = ee.Reducer.minMax()
    .combine({
        reducer2: ee.Reducer.mean(),
        sharedInputs: true
    })
    .combine({
        reducer2: ee.Reducer.percentile([90]),
        sharedInputs: true
    });

var statisticsImage = dem
    .addBands(slope)
    .updateMask(valid);

var results = statisticsImage.reduceRegions({
    collection: areaResults,
    reducer: statisticsReducer,
    crs: crs,
    scale: scale,
    tileScale: 4,
    maxPixelsPerRegion: 100000000
}).map(function (f) {

    var total = ee.Number(
        f.get('terrain_total_ha')
    );

    var validArea = ee.Number(
        f.get('terrain_valid_ha')
    );

    function pct(value) {
        return ee.Number(value)
            .divide(total.max(0.000001))
            .multiply(100);
    }

    var coverage = pct(validArea);

    var slopeLe2 = pct(
        f.get('slope_le_2_ha')
    );

    var slopeLe5 = pct(
        f.get('slope_le_5_ha')
    );

    var slopeGt10 = pct(
        f.get('slope_gt_10_ha')
    );

    var pass = total.gt(0)
        .and(coverage.gte(95))
        .and(slopeLe5.gte(90));

    var status = ee.Algorithms.If(
        coverage.lt(95),
        'insufficient_coverage',
        ee.Algorithms.If(
            pass,
            'terrain_preliminary_pass',
            'terrain_review_required'
        )
    );

    return f.set({
        candidate_id: f.get('cand_id'),

        terrain_coverage_pct: coverage,

        slope_le_2_pct: slopeLe2,
        slope_le_5_pct: slopeLe5,
        slope_gt_10_pct: slopeGt10,

        terrain_screening_pass: pass.int(),
        terrain_status: status,

        terrain_min_coverage_pct: 95,
        terrain_min_area_le_5_pct: 90,

        terrain_resolution_m: scale,
        terrain_crs: crs,

        slope_unit: 'degrees',

        terrain_source:
            'COPERNICUS/DEM/GLO30_2024_1',

        terrain_method:
            'Slope from DSM reprojected to UTM 35N; percentages relative to total rasterized polygon area'
    });
});

var shortlist = results.filter(
    ee.Filter.eq('terrain_screening_pass', 1)
);

var reviewRequired = results.filter(
    ee.Filter.eq('terrain_screening_pass', 0)
);

print('Expected candidates', ids.length);

print('Selected candidates', sites.size());

print('DEM tiles', demCollection.size());

print('Terrain results', results.size());

print(
    'Status counts',
    results.aggregate_histogram('terrain_status')
);

print(
    'Mean terrain coverage (%)',
    results.aggregate_mean('terrain_coverage_pct')
);

print(
    'Mean slope (degrees)',
    results.aggregate_mean('slope_deg_mean')
);

print(
    'Mean area with slope <= 5 degrees (%)',
    results.aggregate_mean('slope_le_5_pct')
);

print(
    'Terrain shortlist',
    shortlist.size()
);

print(
    'Additional review required',
    reviewRequired.size()
);

Map.centerObject(sites, 10);

Map.addLayer(
    dem.clipToCollection(sites),
    {
        min: 70,
        max: 350,
        palette: [
            '2166ac',
            'a6d96a',
            'ffffbf',
            'a6611a'
        ]
    },
    'Elevation',
    false
);

Map.addLayer(
    slope.clipToCollection(sites),
    {
        min: 0,
        max: 10,
        palette: [
            '008000',
            'ffff00',
            'ff0000'
        ]
    },
    'Slope (degrees)',
    false
);

Map.addLayer(
    shortlist.style({
        color: '00a651',
        fillColor: '00a65122',
        width: 2
    }),
    {},
    'Terrain shortlist'
);

Map.addLayer(
    reviewRequired.style({
        color: 'ffa500',
        fillColor: 'ffa50022',
        width: 2
    }),
    {},
    'Terrain review required'
);

var fields = [
    'candidate_id',
    'area_ha',
    'landuse',

    'elevation_m_min',
    'elevation_m_max',
    'elevation_m_mean',
    'elevation_m_p90',

    'slope_deg_min',
    'slope_deg_max',
    'slope_deg_mean',
    'slope_deg_p90',

    'terrain_total_ha',
    'terrain_valid_ha',
    'terrain_coverage_pct',

    'slope_le_2_ha',
    'slope_le_2_pct',

    'slope_le_5_ha',
    'slope_le_5_pct',

    'slope_gt_10_ha',
    'slope_gt_10_pct',

    'terrain_screening_pass',
    'terrain_status',

    'terrain_min_coverage_pct',
    'terrain_min_area_le_5_pct',

    'terrain_resolution_m',
    'terrain_crs',
    'slope_unit',
    'terrain_source',
    'terrain_method'
];

Export.table.toDrive({
    collection: results,
    description: 'RH39_Pilot_Terrain_31_Results',
    fileFormat: 'CSV',
    selectors: fields
});
