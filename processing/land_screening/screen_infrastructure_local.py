"""RH-39: local Geofabrik GIS screening, not construction clearance."""
import argparse
import json
import csv
import fiona
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree, make_valid, transform
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/pilot/land_screening'
METRIC = Transformer.from_crs(4326, 32635, always_xy=True)
GEO = Transformer.from_crs(32635, 4326, always_xy=True)
PADDING_M = 200
# Numerical tolerance only, not a legal setback or minimum obstacle size.
EPS = 1e-6
RAIL = {'rail', 'light_rail', 'narrow_gauge'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def metric(g):
    return transform(g, METRIC.transform, interleaved=False)


def polygonal(g):
    if g.geom_type in ('Polygon', 'MultiPolygon'):
        return g
    if hasattr(g, 'geoms'):
        return unary_union([polygonal(p) for p in g.geoms])
    return Polygon()


def fetch_local(sites, gpkg):
    if not gpkg.is_file():
        raise FileNotFoundError(gpkg)
    layer_names = fiona.listlayers(str(gpkg))
    print('GeoPackage layers:', ', '.join(layer_names), flush=True)
    windows = [metric(shape(f['geometry'])).buffer(PADDING_M) for f in sites]
    window = unary_union(windows)
    bounds = transform(window, GEO.transform, interleaved=False).bounds
    features, issues = [], []
    for kind, keyword in [('buildings', 'buildings'), ('industrial', 'landuse'), ('rail', 'railways')]:
        matches = [name for name in layer_names if keyword in name.lower()]
        if len(matches) != 1:
            raise ValueError(f'Expected exactly one {keyword} layer, found {matches}')
        name = matches[0]
        print(f'Reading local layer: {name}...', flush=True)
        count = 0
        with fiona.open(str(gpkg), layer=name) as src:
            if not src.crs:
                raise ValueError(f'Missing CRS: {name}')
            if 'osm_id' not in src.schema['properties']:
                raise ValueError(f'Missing osm_id in {name}')
            if kind != 'buildings' and 'fclass' not in src.schema['properties']:
                raise ValueError(f'Missing fclass in {name}')
            to_layer = Transformer.from_crs(4326, src.crs, always_xy=True)
            to_geo = Transformer.from_crs(src.crs, 4326, always_xy=True)
            bbox = to_layer.transform_bounds(*bounds, densify_pts=21)
            for row in src.filter(bbox=bbox):
                p = dict(row.properties)
                cls = p.get('fclass')
                if kind == 'industrial' and cls != 'industrial':
                    continue
                if kind == 'rail' and cls not in RAIL:
                    continue
                if kind == 'buildings' and p.get('type') == 'no':
                    continue
                identifier = f'{name}:{p.get("osm_id")}:{row.id}'
                try:
                    g = shape(row.geometry)
                    g = transform(g, to_geo.transform, interleaved=False)
                    if not g.is_valid:
                        g = make_valid(g)
                    if kind != 'rail':
                        g = polygonal(g)
                    elif g.geom_type not in ('LineString', 'MultiLineString'):
                        raise ValueError('Unexpected railway geometry')
                    if g.is_empty or not g.is_valid:
                        raise ValueError('Invalid or empty geometry')
                    if not metric(g).intersects(window):
                        continue
                    tags = {'@id': identifier, 'osm_id': str(p.get('osm_id')), 'source_layer': name,
                            'name': p.get('name'), 'fclass': cls}
                    if kind == 'buildings':
                        tags['building'] = p.get('type') or 'yes'
                    elif kind == 'industrial':
                        tags['landuse'] = 'industrial'
                    else:
                        tags['railway'] = cls
                    features.append({'type': 'Feature', 'geometry': mapping(g), 'properties': tags})
                    count += 1
                except (ValueError, KeyError, TypeError, AttributeError) as ex:
                    issues.append({'source_id': identifier, 'reason': str(ex)})
        print(f'  Local objects retained: {count}', flush=True)
    return {'type': 'FeatureCollection', 'features': features,
            'attribution': '© OpenStreetMap contributors, ODbL 1.0; Geofabrik free GIS extract',
            'source_file': gpkg.name, 'source_size_bytes': gpkg.stat().st_size,
            'source_timestamps': None,
            'processed_at_utc': datetime.now(timezone.utc).isoformat(),
            'queried_candidate_ids': [f['properties']['candidate_id'] for f in sites],
            'query_padding_m': PADDING_M, 'geometry_errors': issues}


class Index:
    def __init__(self, features):
        self.rows = [(metric(shape(f['geometry'])), f['properties']) for f in features]
        if any(g.is_empty or not g.is_valid for g, _ in self.rows):
            raise ValueError('Invalid geometry in infrastructure input')
        self.tree = STRtree([g for g, _ in self.rows])

    def intersect(self, site, linear=False):
        parts, tags = [], []
        for i in self.tree.query(site, predicate='intersects'):
            g, p = self.rows[i]
            part = g.intersection(site)
            if linear:
                part = part.difference(site.boundary)
                value = part.length
            else:
                value = part.area
            if value > EPS:
                parts.append(part)
                tags.append(p)
        merged = unary_union(parts)
        return (merged.length if linear else merged.area), tags


def indexes(infrastructure, roads, perimeters):
    f = infrastructure['features']
    def is_poly(x): return x['geometry']['type'] in ('Polygon', 'MultiPolygon')
    def is_line(x): return x['geometry']['type'] in ('LineString', 'MultiLineString')
    return {
        'buildings': Index([x for x in f if is_poly(x) and x['properties'].get('building') not in (None, 'no')]),
        'industrial': Index([x for x in f if is_poly(x) and x['properties'].get('landuse') == 'industrial']),
        'rail': Index([x for x in f if is_line(x) and x['properties'].get('railway') in RAIL]),
        'roads': Index(roads['features']),
        'perimeters': Index(perimeters['features'])
    }


def evaluate(feature, idx, issues=False):
    site = metric(shape(feature['geometry']))
    if site.is_empty or not site.is_valid or site.area <= 0:
        raise ValueError('Invalid candidate geometry')
    inner = site.buffer(-5)
    out, flags = {}, []
    for name in ('buildings','industrial','rail','roads','perimeters'):
        linear = name in ('rail','roads')
        value, tags = idx[name].intersect(site, linear)
        if linear:
            inner_value, _ = idx[name].intersect(inner, True) if not inner.is_empty else (0, [])
            out[name+'_inside_m'] = round(value, 3)
            out[name+'_inner5m_m'] = round(inner_value, 3)
        else:
            out[name+'_overlap_m2'] = round(value, 3)
            out[name+'_overlap_pct'] = round(value/site.area*100, 6)
        key = 'facility_id' if name == 'perimeters' else '@id'
        out[name+'_ids'] = sorted({str(t[key]) for t in tags if t.get(key) is not None})
        if name == 'industrial':
            out['industrial_overlap_names'] = sorted({t['name'] for t in tags if t.get('name')})
        if value > EPS:
            flags.append(name)
    if issues:
        flags.append('incomplete_osm_geometry_review')
    out.update(infrastructure_review_flags=flags,
               infrastructure_status=('mapped_infrastructure_review_required' if flags else 'no_overlap_or_interior_crossing_detected_in_supplied_layers'),
               infrastructure_screening_pass=not flags,
               combined_screening_status=('additional_review_required' if flags else 'priority_preliminary_review_pending'))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, default=DATA/'osm_land_flood_results.geojson')
    ap.add_argument('--roads', type=Path, default=DATA/'osm_pilot_roads.geojson')
    ap.add_argument('--perimeters', type=Path, default=ROOT/'data/pilot/perimeters.geojson')
    ap.add_argument('--cache', type=Path, default=DATA/'osm_pilot_infrastructure.geojson')
    ap.add_argument('--output-dir', type=Path, default=DATA)
    ap.add_argument('--gpkg', type=Path, required=True, help='Extracted Geofabrik Romania GeoPackage')
    ap.add_argument('--facilities', type=Path, default=ROOT/'data/pilot/facilities.csv')
    args = ap.parse_args()
    data, roads, perimeters = load(args.input), load(args.roads), load(args.perimeters)
    features = data['features']
    ids = [f['properties']['candidate_id'] for f in features]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate candidate IDs')
    sites = [f for f in features if f['properties'].get('flood_preliminary_continue') is True]
    if not sites:
        raise ValueError('No candidates continuing from flood screening')
    facilities = {f['properties']['facility_id'] for f in perimeters['features']}
    with args.facilities.open(encoding='utf-8-sig', newline='') as file:
        expected = {r['facility_id'] for r in csv.DictReader(file)}
    if facilities != expected:
        raise ValueError(f'Perimeter coverage mismatch: missing={expected-facilities}, extra={facilities-expected}')
    # Confirm the road download covers the candidate bounds.
    bbox = roads.get('query_bbox_wgs84')
    if not bbox:
        raise ValueError('Road query bounds missing')
    w,s,e,n = bbox
    for f in sites:
        a,b,c,d = shape(f['geometry']).bounds
        if not (w<=a and s<=b and e>=c and n>=d):
            raise ValueError('Road query does not cover all sites')
    infrastructure = fetch_local(sites, args.gpkg)
    save(args.cache, infrastructure)
    issues = infrastructure.get('geometry_errors', [])
    idx = indexes(infrastructure, roads, perimeters)
    counts = Counter()
    for f in features:
        p = f['properties']
        if p.get('flood_preliminary_continue') is not True:
            p.update(infrastructure_evaluated=False, infrastructure_screening_pass=None,
                     infrastructure_status='not_evaluated_previous_screening', infrastructure_review_flags=None)
            continue
        p.update(evaluate(f, idx, bool(issues)))
        p.update(infrastructure_evaluated=True,
                 infrastructure_source='OpenStreetMap via Geofabrik free GIS GeoPackage; previous OSM road extract and supplied pilot perimeters',
                 infrastructure_source_timestamps=infrastructure.get('source_timestamps'),
                 infrastructure_source_file=infrastructure['source_file'],
                 infrastructure_method='EPSG:32635; union polygon intersections and interior line intersections excluding exact boundary; 5m inward diagnostic only',
                 infrastructure_coverage_limitations='OSM completeness unknown; Geofabrik free GIS layer selection may differ from raw OSM tags; selected road/rail classes; different source snapshot dates possible; not legal setbacks; ANAR and visual review still pending')
        counts.update(p['infrastructure_review_flags'])
        if p['infrastructure_review_flags']:
            print(f'Review: {p["candidate_id"]} {p["infrastructure_review_flags"]}')
    shortlisted = [f for f in sites if f['properties']['infrastructure_screening_pass']]
    save(args.output_dir/'osm_land_infrastructure_results.geojson', data)
    save(args.output_dir/'osm_land_infrastructure_shortlist.geojson', {**data,'features':shortlisted})
    print('\n========== INFRASTRUCTURE SCREENING ==========')
    print(f'Total candidates: {len(features)}')
    print(f'Evaluated candidates: {len(sites)}')
    print(f'Roads reused: {len(roads["features"])}')
    print(f'Industrial facility perimeters: {len(facilities)}')
    for name, index in idx.items():
        print(f'{name} mapped objects: {len(index.rows)}; candidates flagged: {counts[name]}')
    print(f'OSM geometry errors: {len(issues)}')
    print(f'No mapped overlap or interior crossing: {len(shortlisted)}')
    print(f'Additional infrastructure review required: {len(sites)-len(shortlisted)}')
    print(f'Not evaluated: {len(features)-len(sites)}')
    print('Saved: osm_pilot_infrastructure.geojson')
    print('Saved: osm_land_infrastructure_results.geojson')
    print('Saved: osm_land_infrastructure_shortlist.geojson')


if __name__ == '__main__':
    main()
