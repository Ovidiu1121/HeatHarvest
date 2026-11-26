"""Associate screened pilot land polygons with industrial facility footprints.

Run from repository root: python -m processing.land_screening.associate_facilities
All distances are straight-line projected geometry distances, not pipe routes.
"""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import Point, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / 'data' / 'pilot'
LAND = PILOT / 'land_screening'
CRS = 'EPSG:32635'
PROJECT = Transformer.from_crs('EPSG:4326', CRS, always_xy=True)


def projected(geom):
    return transform(geom, PROJECT.transform, interleaved=False)


def polygon(feature, label):
    g = shape(feature['geometry'])
    if g.geom_type not in ('Polygon', 'MultiPolygon') or g.is_empty or not g.is_valid:
        raise ValueError(f'Invalid polygon: {label}')
    if not all(math.isfinite(x) for x in g.bounds):
        raise ValueError(f'Nonfinite coordinates: {label}')
    minx, miny, maxx, maxy = g.bounds
    if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
        raise ValueError(f'Expected WGS84 coordinates: {label}')
    g = projected(g)
    if g.is_empty or not g.is_valid or not math.isfinite(g.area) or g.area <= 0:
        raise ValueError(f'Invalid projected polygon: {label}')
    return g


def load_collection(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('type') != 'FeatureCollection' or not isinstance(data.get('features'), list):
        raise ValueError(f'Expected GeoJSON FeatureCollection: {path}')
    return data


def load_facilities(csv_path, perimeters_path):
    with csv_path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError('No facilities in CSV')
    footprints = {}
    for f in load_collection(perimeters_path)['features']:
        p = f['properties']
        fid = p['facility_id']
        footprints.setdefault(fid, []).append((polygon(f, fid), p))
    facilities = []
    seen = set()
    for row in rows:
        fid = row['facility_id'].strip()
        if not fid or fid in seen:
            raise ValueError(f'Blank or duplicate facility ID: {fid}')
        seen.add(fid)
        lat, lon = float(row['latitude']), float(row['longitude'])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f'Invalid facility coordinates: {fid}')
        point = projected(Point(lon, lat))
        parts = footprints.get(fid, [])
        # Do not silently replace a missing footprint with a point. The pilot
        # has all five footprints and distance semantics must stay consistent.
        if not parts:
            raise ValueError(f'Missing perimeter for facility {fid}')
        footprint = unary_union([g for g, _ in parts])
        statuses = sorted({p.get('perimeter_status') or 'not_documented' for _, p in parts})
        facilities.append((row, point, footprint, statuses))
        print(f'{fid}: point-to-footprint distance = {point.distance(footprint):.2f} m')
    unknown = set(footprints) - seen
    if unknown:
        raise ValueError(f'Perimeters without facility metadata: {sorted(unknown)}')
    return facilities


def tier(p):
    evaluated = p['infrastructure_evaluated']
    passed = p['infrastructure_screening_pass']
    if evaluated is True and passed is True:
        return 'preliminary_priority'
    if evaluated is True and passed is False:
        return 'infrastructure_review_required'
    if evaluated is False and passed is None:
        return 'not_evaluated_infrastructure'
    raise ValueError(f"Inconsistent infrastructure status: {p.get('candidate_id')}")


def associate(data, facilities, radius_m):
    pairs, seen, priority = [], set(), []
    for feature in data['features']:
        p = feature['properties']
        cid = p['candidate_id']
        if not cid or cid in seen:
            raise ValueError(f'Blank or duplicate candidate ID: {cid}')
        seen.add(cid)
        group = tier(p)
        g = polygon(feature, cid)
        distances = []
        for row, point, footprint, statuses in facilities:
            perimeter_m = g.distance(footprint)
            point_m = g.distance(point)
            distances.append((perimeter_m, point_m, row, statuses))
        distances.sort(key=lambda item: (item[0], item[2]['facility_id']))
        links = []
        for perimeter_m, point_m, row, statuses in distances:
            if perimeter_m > radius_m:
                continue
            link = {
                'facility_id': row['facility_id'],
                'facility_name': row['name'],
                'industrial_sector': row.get('industrial_sector'),
                'operational_status': row.get('operational_status'),
                'coordinate_status': row.get('coordinate_status'),
                'perimeter_status': statuses,
                'distance_to_perimeter_m': round(perimeter_m, 3),
                'distance_to_point_m': round(point_m, 3),
                'within_point_radius': point_m <= radius_m,
            }
            links.append(link)
            pairs.append({'candidate_id': cid, 'association_tier': group,
                          'area_ha': p['area_ha'], **link,
                          'perimeter_status': '; '.join(statuses)})
        nearest = distances[0]
        p.update({
            'facility_association_tier': group,
            'facility_association_radius_m': radius_m,
            'facility_association_crs': CRS,
            'facility_association_method': 'minimum polygon-to-facility-footprint distance; point distance retained separately',
            'facility_association_status': 'geographic_matches_found' if links else 'no_match_within_radius',
            'associated_facility_count': len(links),
            'associated_facilities': links,
            'nearest_facility_id': nearest[2]['facility_id'],
            'nearest_facility_name': nearest[2]['name'],
            'nearest_facility_perimeter_distance_m': round(nearest[0], 3),
            'nearest_facility_point_distance_m': round(nearest[1], 3),
            'nearest_facility_within_radius': nearest[0] <= radius_m,
            'heat_supply_feasibility_status': 'not_evaluated',
        })
        if group == 'preliminary_priority':
            priority.append(feature)
    return pairs, priority


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=LAND / 'osm_land_infrastructure_results.geojson')
    parser.add_argument('--facilities', type=Path, default=PILOT / 'facilities.csv')
    parser.add_argument('--perimeters', type=Path, default=PILOT / 'perimeters.geojson')
    parser.add_argument('--output-dir', type=Path, default=LAND)
    parser.add_argument('--radius-km', type=float, default=10.0)
    args = parser.parse_args()
    if not math.isfinite(args.radius_km) or args.radius_km <= 0:
        parser.error('--radius-km must be positive and finite')
    radius_m = args.radius_km * 1000
    data = load_collection(args.input)
    facilities = load_facilities(args.facilities, args.perimeters)
    pairs, priority = associate(data, facilities, radius_m)
    counts = Counter(f['properties']['facility_association_tier'] for f in data['features'])
    links_by_tier = Counter(p['association_tier'] for p in pairs)
    by_facility = Counter(p['facility_id'] for p in pairs if p['association_tier'] == 'preliminary_priority')
    no_match = sum(not f['properties']['associated_facilities'] for f in data['features'])
    data['facility_association'] = {
        'radius_m': radius_m, 'crs': CRS,
        'input_search_area_note': 'Existing candidate universe is unchanged; original land extraction used point-based search buffers.',
        'distance_definition': 'Minimum distance between filled polygon geometries; zero if touching or overlapping.',
        'limitations': 'Pilot footprint approximations, not surveyed legal boundaries. No pipe route, availability, capacity or land suitability confirmed.',
        'sources': [args.input.name, args.facilities.name, args.perimeters.name],
    }
    shortlist = {**data, 'features': priority}
    fields = ['candidate_id', 'association_tier', 'area_ha', 'facility_id', 'facility_name',
              'industrial_sector', 'operational_status', 'coordinate_status', 'perimeter_status',
              'distance_to_perimeter_m', 'distance_to_point_m', 'within_point_radius']
    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = ['osm_land_facility_results.geojson', 'osm_land_facility_shortlist.geojson', 'osm_land_facility_pairs.csv']
    write_json(args.output_dir / outputs[0], data)
    write_json(args.output_dir / outputs[1], shortlist)
    with (args.output_dir / outputs[2]).open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(pairs)
    print('\n========== FACILITY ASSOCIATION ==========')
    print(f"Total candidates: {len(data['features'])}")
    print(f'Industrial facilities: {len(facilities)}')
    print(f'Radius: {radius_m:g} m (perimeter-based)')
    print(f'Total geographic pairs: {len(pairs)}')
    for group in ('preliminary_priority', 'infrastructure_review_required', 'not_evaluated_infrastructure'):
        print(f'{group}: {counts[group]} candidates; {links_by_tier[group]} pairs')
    print(f'Candidates without geographic match: {no_match}')
    print(f'Pairs beyond point radius but within perimeter radius: {sum(not p["within_point_radius"] for p in pairs)}')
    print('Priority pairs by facility:')
    for row, _, _, _ in facilities:
        print(f'  {row["facility_id"]}: {by_facility[row["facility_id"]]}')
    for name in outputs:
        print(f'Saved: {name}')


if __name__ == '__main__':
    main()
