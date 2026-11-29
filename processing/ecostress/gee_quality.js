// Earth Engine Code Editor template. Prepend CONFIG with prepare_gee.py.
// Pixel and reference-area logic carried forward from the RH-27 quality script.
// AOIs, perimeters and saved rings: HeatHarvest pilot data, derived from
// OpenStreetMap contributors (ODbL 1.0).
// Built-up reference: ESA WorldCover 2021 (CC BY 4.0).
// Thermal product: NASA LP DAAC ECO_L2T_LSTE.002.

var area = ee.Geometry.MultiPoint(CONFIG.points).bounds(1).buffer(3000, 1);
var images = ee.ImageCollection(CONFIG.collection)
    .filterBounds(area)
    .filterDate(CONFIG.startDate, CONFIG.endDate)
    .sort('system:time_start');
var imageList = images.toList(images.size().max(1));

function geometry(obj) { return ee.Geometry(obj); }
function ringFor(fid) {
  if (CONFIG.savedRings[fid]) return geometry(CONFIG.savedRings[fid]);
  var own = geometry(CONFIG.perimeters[fid]);
  var ring = own.buffer(2000, 1).difference(own.buffer(500, 1), 1);
  Object.keys(CONFIG.perimeters).forEach(function(other) {
    if (other !== fid) ring = ring.difference(geometry(CONFIG.perimeters[other]).buffer(100, 1), 1);
  });
  return ring;
}
var wc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map');
// Preserve Landsat reference land-cover criterion: >=50% built at 100 m.
var built = wc.eq(50).reduceResolution({reducer: ee.Reducer.mean(), maxPixels: 1024})
    .reproject(ee.Projection('EPSG:32635').atScale(100)).gte(0.5);
// Native 70 m grid for counts and temperatures, not Landsat's 30 m grid.
// Unweighted sum counts pixel centers. Missing pixels contribute zero, not valid LST.
function flags(image) {
  var lst = image.select('LST');
  var err = image.select('LST_err');
  var cloud = image.select('cloud');
  var water = image.select('water');
  var qa = image.select('QC').toInt().bitwiseAnd(3);
  var raw = lst.gt(0).unmask(0, false);
  var cloudKnown = cloud.eq(0).or(cloud.eq(1));
  var clear = cloud.eq(0);
  var land = water.eq(0);
  var errKnown = err.gt(0);
  var base = raw.and(clear).and(land).and(errKnown);
  var strict = base.and(qa.eq(0)).and(err.lte(3));
  var relaxed = base.and(qa.lte(1)).and(err.lte(3));
  var relaxed4 = base.and(qa.lte(1)).and(err.lte(4));
  function bin(b, name) {return b.unmask(0, false).rename(name).toByte();}
  var counts = ee.Image.cat([
    ee.Image.constant(1).rename('total'), bin(raw,'lst_present'),
    bin(cloudKnown,'cloud_known'), bin(cloud.eq(1),'cloudy'),
    bin(raw.and(clear),'lst_clear'), bin(raw.and(clear).and(land),'clear_land'),
    bin(base.and(qa.eq(0)),'qa0_before_error'),
    bin(base.and(qa.eq(1)),'qa1_before_error'),
    bin(strict,'strict_3k'), bin(relaxed,'relaxed_3k'), bin(relaxed4,'relaxed_4k')
  ]);
  // Statistics for the provisional relaxed-3K screen, and error before cutoff.
  // No temperatures are fabricated for masked or missing pixels.
  var values = ee.Image.cat([
    lst.subtract(273.15).updateMask(relaxed).rename('lst_c'),
    err.updateMask(base.and(qa.lte(1))).rename('err_before_cutoff_k'),
    err.updateMask(relaxed).rename('err_used_k'),
    image.select('view_zenith').updateMask(relaxed).rename('view_zenith_deg')
  ]);
  return {counts: counts, values: values, projection: lst.projection()};
}
function stats(bands, region, mask, prefix) {
  var counts = bands.counts.updateMask(mask).reduceRegion({
    reducer: ee.Reducer.sum().unweighted(), geometry: region,
    crs: bands.projection, maxPixels: 1e7, tileScale: 2
  });
  var values = bands.values.updateMask(mask).reduceRegion({
    reducer: ee.Reducer.mean().combine({reducer2: ee.Reducer.percentile([50,90,99]), sharedInputs:true}),
    geometry: region, crs: bands.projection, maxPixels: 1e7, tileScale: 2
  });
  var dict = counts.combine(values);
  var keys = dict.keys();
  return ee.Dictionary.fromLists(keys.map(function(key){return ee.String(prefix).cat(ee.String(key));}),dict.values(keys));
}
// Solar classification is computed offline from the UTC timestamps.
function inventoryFor(fid) {
  var aoi = geometry(CONFIG.aois[fid]);
  var ring = ringFor(fid);
  return ee.FeatureCollection(imageList.map(function(item) {
    var image = ee.Image(item);
    var bands = flags(image);
    var info = ee.Dictionary({
      facility_id: fid,
      image_id: image.get('system:index'),
      timestamp_ms: image.date().millis(),
      datetime_utc: image.date().format('yyyy-MM-dd HH:mm:ss', 'UTC'),
      reference_type: 'built_100m_worldcover_sampled_on_ecostress_grid',
      period_start_utc: CONFIG.startDate,
      period_end_utc_exclusive: CONFIG.endDate,
      geometry_sha256: CONFIG.geometryHash
    });
    return ee.Feature(null, info.combine(stats(bands, aoi, ee.Image.constant(1), 'aoi_'))
      .combine(stats(bands, ring, built, 'ref_')));
  }));
}

print('Candidate images in the configured UTC period', images.size());
Map.centerObject(area, 11);
CONFIG.facilityIds.forEach(function(fid) {
  var name = 'RH30_quality_' + fid;
  Map.addLayer(geometry(CONFIG.aois[fid]), {color: 'orange'}, fid + ' AOI');
  Map.addLayer(ringFor(fid), {color: 'blue'}, fid + ' reference ring', false);
  Export.table.toDrive({
    collection: inventoryFor(fid),
    description: name,
    folder: 'HeatHarvest_RH30_draft',
    fileNamePrefix: name,
    fileFormat: 'CSV',
    selectors: CONFIG.selectors
  });
});
