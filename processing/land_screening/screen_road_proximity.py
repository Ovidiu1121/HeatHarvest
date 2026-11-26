"""RH-39: preliminary mapped road proximity (not verified access)."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pyproj import Transformer
from shapely import transform, STRtree
from shapely.geometry import LineString, shape, mapping, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data' / 'pilot' / 'land_screening'
THRESHOLD = 500
PADDING = 2000
REGULAR = {'living_street', 'primary', 'residential', 'secondary', 'tertiary', 'unclassified'}
LOCAL = {'service', 'track'}
OTHER = {'motorway', 'trunk', 'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link'}
ALLOWED = {'yes', 'designated', 'permissive'}
EXCLUDED_SERVICE = {'drive-through', 'driveway', 'emergency_access', 'parking_aisle'}
ACCESS_KEYS = ('access', 'motor_vehicle', 'vehicle', 'motorcar')
DETAIL_KEYS = ('highway', 'surface', *ACCESS_KEYS, 'service')
TO_METRIC = Transformer.from_crs(4326, 32635, always_xy=True)
TO_GEO = Transformer.from_crs(32635, 4326, always_xy=True)


def metric(g):
    return transform(g, TO_METRIC.transform, interleaved=False)


def classify(tags):
    if any(k in tags and tags[k] is not None and tags[k] not in ALLOWED for k in ACCESS_KEYS):
        return 'excluded'
    highway = tags.get('highway')
    if highway in REGULAR:
        return 'regular'
    if highway in LOCAL and tags.get('service') not in EXCLUDED_SERVICE:
        return 'service_track'
    return 'excluded'


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def fetch(sites):
    # Reuse the repository's existing retry and request function.
    from processing.pilot.fetch_osm_perimeters import run_overpass
    region = unary_union([metric(shape(f['geometry'])) for f in sites]).envelope.buffer(PADDING).envelope
    west, south, east, north = transform(region, TO_GEO.transform, interleaved=False).bounds
    midx, midy = (west + east) / 2, (south + north) / 2
    tiles = [(south, west, midy, midx), (south, midx, midy, east),
             (midy, west, north, midx), (midy, midx, north, east)]
    pattern = '^(' + '|'.join(sorted(REGULAR | LOCAL | OTHER)) + ')$'
    unique = {}
    timestamps = []
    for i, bounds in enumerate(tiles, 1):
        bbox = ','.join(f'{v:.8f}' for v in bounds)
        query = f'[out:json][timeout:90];way["highway"~"{pattern}"]({bbox});out geom;'
        print(f'Requesting OSM roads, tile {i}/{len(tiles)}...', flush=True)
        result = run_overpass(query)
        if result.get('remark') or not isinstance(result.get('elements'), list):
            raise RuntimeError(f'Incomplete Overpass response: {result.get("remark", "missing elements")}')
        timestamps.append(result.get('osm3s', {}).get('timestamp_osm_base'))
        for e in result['elements']:
            if e.get('type') != 'way':
                continue
            coords = [(p['lon'], p['lat']) for p in e.get('geometry', [])]
            if len(coords) < 2:
                raise ValueError(f'Missing road geometry: way/{e["id"]}')
            key = f'way/{e["id"]}'
            unique[key] = {'type': 'Feature', 'geometry': mapping(LineString(coords)),
                           'properties': {**e.get('tags', {}), '@id': key}}
    if not unique:
        raise RuntimeError('No roads returned; cannot establish proximity screening.')
    return {'type': 'FeatureCollection', 'features': list(unique.values()),
            'attribution': '© OpenStreetMap contributors, ODbL 1.0',
            'query_bbox_wgs84': [west, south, east, north],
            'query_padding_m': PADDING, 'source_timestamps': timestamps,
            'retrieved_at_utc': datetime.now(timezone.utc).isoformat()}


class RoadIndex:
    def __init__(self, features):
        self.roads = []
        for f in features:
            tags = f['properties']
            group = classify(tags)
            if group == 'excluded':
                continue
            g = metric(shape(f['geometry']))
            if g.is_empty or g.geom_type not in {'LineString', 'MultiLineString'}:
                raise ValueError(f'Invalid road geometry: {tags.get("@id")}')
            self.roads.append((group, g, tags))
        self.groups = {}
        for group in ('regular', 'service_track', 'eligible'):
            rows = [r for r in self.roads if group == 'eligible' or r[0] == group]
            self.groups[group] = (rows, STRtree([r[1] for r in rows]) if rows else None)

    def nearest(self, polygon, group):
        rows, tree = self.groups[group]
        if tree is None:
            return None, None
        indices, distances = tree.query_nearest(polygon, all_matches=True, return_distance=True)
        idx, dist = min(zip(indices, distances), key=lambda x: (x[1], str(rows[x[0]][2].get('@id'))))
        return float(dist), rows[idx][2]


def evaluate(feature, index, source_timestamp):
    p = feature['properties']
    polygon = metric(shape(feature['geometry']))
    if polygon.is_empty or not polygon.is_valid:
        raise ValueError(f'Invalid site: {p.get("candidate_id")}')
    out = {}
    regular_distance = None
    for group in ('regular', 'service_track', 'eligible'):
        distance, tags = index.nearest(polygon, group)
        if group == 'regular':
            regular_distance = distance
        out[f'{group}_road_distance_m'] = round(distance, 2) if distance is not None else None
        out[f'{group}_road_osm_id'] = tags.get('@id') if tags else None
        for k in DETAIL_KEYS:
            out[f'{group}_road_{k}'] = tags.get(k) if tags else None
    passed = regular_distance is not None and regular_distance <= THRESHOLD
    out.update(road_distance_m=out['regular_road_distance_m'], road_threshold_m=THRESHOLD,
               road_screening_within_500m=passed, road_evaluated=True,
               road_screening_status='mapped_regular_road_within_500m' if passed else 'no_mapped_regular_road_detected_within_500m',
               road_access_status='unverified', road_source='OpenStreetMap via Overpass API',
               road_source_timestamp=source_timestamp,
               road_distance_method='Minimum planar polygon-to-road centerline distance, EPSG:32635; nearest among fetched eligible roads; service/track separate.',
               road_coverage_limitations='OSM completeness unknown; missing access tags do not establish permission; no verified entrance, route or legal access. Distances limited to fetched road inventory.')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', type=Path, default=DATA)
    ap.add_argument('--reuse-roads', action='store_true', help='Reuse this stage\'s saved regional road snapshot, if already fetched.')
    args = ap.parse_args()
    data = args.data_dir
    all_data = load(data / 'osm_land_dynamicworld_results.geojson')
    sites = load(data / 'osm_land_dynamicworld_shortlist.geojson')['features']
    all_features = all_data['features']
    by_id = {f['properties']['candidate_id']: f for f in all_features}
    ids = [f['properties']['candidate_id'] for f in sites]
    expected = {i for i, f in by_id.items() if f['properties'].get('dw_screening_pass') == 1}
    if len(by_id) != len(all_features) or len(ids) != len(set(ids)) or set(ids) != expected or not ids:
        raise ValueError('Dynamic World shortlist mismatch or duplicate IDs.')
    if any(f['geometry'] != by_id[f['properties']['candidate_id']]['geometry'] for f in sites):
        raise ValueError('Dynamic World shortlist geometries differ from the complete dataset.')
    raw_path = data / 'osm_pilot_roads.geojson'
    roads = load(raw_path) if args.reuse_roads else fetch(sites)
    if args.reuse_roads:
        bbox = roads.get('query_bbox_wgs84')
        region = unary_union([metric(shape(f['geometry'])) for f in sites]).envelope.buffer(THRESHOLD + 20)
        if not bbox or not metric(box(*bbox)).covers(region):
            raise ValueError('Saved regional road snapshot does not cover the current shortlist plus threshold; fetch again.')
    else:
        save(raw_path, roads)
    index = RoadIndex(roads['features'])
    if not index.groups['regular'][0]:
        raise RuntimeError('No eligible regular roads in returned inventory; check extraction before screening.')
    stamps = [s for s in roads.get('source_timestamps', []) if s]
    stamp = min(stamps) if stamps else None
    selected = set(ids)
    passed = []
    for f in all_features:
        p = f['properties']
        if p['candidate_id'] in selected:
            p.update(evaluate(f, index, stamp))
            if p['road_screening_within_500m']:
                passed.append(f)
        else:
            p.update(road_evaluated=False, road_screening_status='not_evaluated', road_screening_within_500m=None)
    counts = Counter(classify(f['properties']) for f in roads['features'])
    meta = {'threshold_m': THRESHOLD, 'distance_crs': 'EPSG:32635', 'query_padding_m': PADDING,
            'regular_highways': sorted(REGULAR), 'local_highways': sorted(LOCAL),
            'allowed_explicit_access_values': sorted(ALLOWED), 'excluded_service_values': sorted(EXCLUDED_SERVICE),
            'source_timestamps': roads.get('source_timestamps'), 'attribution': roads.get('attribution')}
    all_data['road_analysis'] = meta
    save(data / 'osm_land_road_results.geojson', all_data)
    save(data / 'osm_land_road_shortlist.geojson', {**all_data, 'features': passed})
    print('\n========== ROAD PROXIMITY ==========', flush=True)
    print(f'Total candidates: {len(all_features)}')
    print(f'Dynamic World shortlist: {len(sites)}')
    print(f'OSM roads retrieved: {len(roads["features"])}')
    print(f'Eligible regular roads: {counts["regular"]}')
    print(f'Eligible service/track roads: {counts["service_track"]}')
    print(f'Excluded roads: {counts["excluded"]}')
    print(f'Regular road within {THRESHOLD} m: {len(passed)}')
    print(f'Review required: {len(sites) - len(passed)}')
    print(f'Not evaluated: {len(all_features) - len(sites)}')
    for name in ('osm_pilot_roads.geojson', 'osm_land_road_results.geojson', 'osm_land_road_shortlist.geojson'):
        print(f'Saved: {name}')


if __name__ == '__main__':
    main()
