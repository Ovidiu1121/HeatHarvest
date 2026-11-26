"""RH-39: preliminary JRC RP100 flood signal; NoData is not dry land."""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_window
from rasterio.errors import WindowError
from shapely.geometry import shape, box
from shapely import transform
from pyproj import Transformer

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / 'data' / 'pilot' / 'land_screening'
SOURCE = ('Copernicus EMS EFAS / European Commission JRC, River flood hazard '
          'maps for Europe and the Mediterranean Basin region v3.1.1, RP100')
METHOD = ('Exact polygon intersection with native 3 arc-second raster cells; '
          'areas in EPSG:32635; positive depth only; NoData not verified dry.')


def measure(geometry, raster):
    project = Transformer.from_crs('EPSG:4326', 'EPSG:32635', always_xy=True).transform
    total = transform(geometry, project, interleaved=False).area
    if total <= 0 or not geometry.is_valid:
        raise ValueError('Invalid or empty candidate geometry')
    extent_area = valid_area = flood_area = 0.0
    count = 0
    max_depth = None
    try:
        window = geometry_window(raster, [geometry.__geo_interface__])
    except WindowError:
        window = None
    if window is not None:
        data = raster.read(1, window=window, masked=True)
        affine = raster.window_transform(window)
        mask = np.ma.getmaskarray(data)
        for row in range(data.shape[0]):
            for col in range(data.shape[1]):
                x1, y1 = affine * (col, row)
                x2, y2 = affine * (col + 1, row + 1)
                part = geometry.intersection(box(min(x1,x2), min(y1,y2), max(x1,x2), max(y1,y2)))
                if part.is_empty or part.area == 0:
                    continue
                area = transform(part, project, interleaved=False).area
                if area <= 0:
                    continue
                extent_area += area
                if mask[row, col]:
                    continue
                depth = float(data.data[row, col])
                if not np.isfinite(depth) or depth < 0:
                    continue
                valid_area += area
                if depth > 0:
                    flood_area += area
                    count += 1
                    max_depth = depth if max_depth is None else max(max_depth, depth)
    def pct(value):
        return round(max(0.0, min(100.0, value / total * 100)), 6)
    if count:
        hazard = 'modelled_positive_depth_overlap'
        status = 'additional_review_required'
    elif extent_area / total < 0.9999:
        hazard = 'incomplete_raster_extent_coverage'
        status = 'additional_review_required'
    else:
        hazard = ('no_positive_depth_detected_nodata_not_verified_dry'
                  if valid_area / total < 0.999999 else 'no_positive_depth_detected_valid_cells')
        status = 'no_positive_signal_in_jrc_raster_not_clearance'
    return {
        'flood_hazard_status': hazard,
        'flood_overlap_ha': round(flood_area / 10000, 6),
        'flood_overlap_pct': pct(flood_area),
        'flood_max_depth_m': max_depth,
        'flood_data_coverage_pct': pct(valid_area),
        'flood_nodata_pct': pct(max(0.0, extent_area - valid_area)),
        'flood_raster_extent_coverage_pct': pct(extent_area),
        'flood_outside_extent_pct': pct(max(0.0, total - extent_area)),
        'flood_positive_pixel_count': count,
        'flood_screening_status': status,
        'flood_official_anar_site_review_status': 'pending',
        'flood_source': SOURCE,
        'flood_source_url': 'https://doi.org/10.2905/JRC.WPE5YRR',
        'flood_license': 'ODbL 1.0',
        'flood_attribution': '© European Union, 1995-2026; Copernicus Emergency Management Service / JRC',
        'flood_return_period_years': 100,
        'flood_nodata_value': raster.nodata,
        'flood_method': METHOD,
        'flood_preliminary_continue': status == 'no_positive_signal_in_jrc_raster_not_clearance',
    }


def validate_raster(raster):
    if raster.crs is None or raster.crs.to_epsg() != 4326:
        raise ValueError('Expected JRC native EPSG:4326 raster')
    if raster.count != 1 or raster.nodata != -9999:
        raise ValueError('Unexpected raster band count or NoData value')
    if (abs(raster.transform.a - 1/1200) > 1e-10 or
        abs(raster.transform.e + 1/1200) > 1e-10 or
        raster.transform.b != 0 or raster.transform.d != 0):
        raise ValueError('Expected unrotated native 3 arc-second raster')
    if raster.scales != (1.0,) or raster.offsets != (0.0,):
        raise ValueError('Unexpected depth scale or offset')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raster', type=Path, required=True)
    parser.add_argument('--input', type=Path, default=DATA_DIR / 'osm_land_protected_results.geojson')
    parser.add_argument('--output-dir', type=Path, default=DATA_DIR)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding='utf-8'))
    features = data['features']
    ids = [f['properties']['candidate_id'] for f in features]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate candidate IDs')
    evaluated = []
    shortlist = []
    with rasterio.open(args.raster) as raster:
        validate_raster(raster)
        for f in features:
            p = f['properties']
            if p.get('road_terrain_protected_screening_pass') is not True:
                p.update(flood_screening_status='not_evaluated',
                         flood_hazard_status='not_evaluated',
                         flood_preliminary_continue=None,
                         flood_official_anar_site_review_status='not_evaluated')
                continue
            p.update(measure(shape(f['geometry']), raster))
            evaluated.append(f)
            if p['flood_preliminary_continue']:
                shortlist.append(f)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out = args.output_dir / 'osm_land_flood_results.geojson'
    short = args.output_dir / 'osm_land_flood_shortlist.geojson'
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    short.write_text(json.dumps({**data, 'features': shortlist}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    counts = Counter(f['properties']['flood_hazard_status'] for f in evaluated)
    print('========== FLOOD HAZARD SCREENING ==========')
    print(f'Total candidates: {len(features)}')
    print(f'Evaluated candidates: {len(evaluated)}')
    print(f'Positive depth overlap: {counts["modelled_positive_depth_overlap"]}')
    print(f'No positive signal (NoData present): {counts["no_positive_depth_detected_nodata_not_verified_dry"]}')
    print(f'No positive signal (valid cells): {counts["no_positive_depth_detected_valid_cells"]}')
    print(f'Incomplete raster extent: {counts["incomplete_raster_extent_coverage"]}')
    print(f'Preliminary shortlist (not clearance): {len(shortlist)}')
    print(f'Not evaluated: {len(features)-len(evaluated)}')
    print(f'Official ANAR review pending: {len(evaluated)}')
    print(f'Saved: {out.name}')
    print(f'Saved: {short.name}')


if __name__ == '__main__':
    main()
