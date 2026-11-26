"""RH-39: mapped infrastructure screening, not construction clearance."""
import argparse
import hashlib
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree, make_valid, transform
from shapely.geometry import LineString, Polygon, mapping, shape
from shapely.ops import polygonize_full, unary_union

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/pilot/land_screening'
METRIC = Transformer.from_crs(4326, 32635, always_xy=True)
GEO = Transformer.from_crs(32635, 4326, always_xy=True)
PADDING_M = 200
BATCH_SIZE = 2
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


def coords(points):
    return [(p['lon'], p['lat']) for p in points]


def rings(lines):
    if not lines:
        return []
    polygons, cuts, dangles, invalid = polygonize_full(lines)
    if any(not g.is_empty for g in (cuts, dangles, invalid)):
        raise ValueError('Incomplete multipolygon rings')
    # Include each distinct ring once, including nested rings.
    found = {}
    for poly in polygons.geoms:
        for ring in [poly.exterior, *poly.interiors]:
            g = Polygon(ring).normalize()
            found[g.wkb] = g
    return list(found.values())


def osm_polygon(e):
    if e['type'] == 'way':
        xy = coords(e.get('geometry', []))
        if len(xy) < 4 or xy[0] != xy[-1]:
            raise ValueError('Open or incomplete polygon way')
        return polygonal(make_valid(Polygon(xy)))
    if e['type'] != 'relation':
        raise ValueError('Unsupported polygon object')
    groups = {'outer': [], 'inner': []}
    for member in e.get('members', []):
        role = member.get('role')
        if role not in groups:
            if member.get('type') in ('way', 'relation'):
                raise ValueError('Unsupported relation member role')
            continue
        xy = coords(member.get('geometry', []))
        if len(xy) < 2:
            raise ValueError('Missing relation member geometry')
        groups[role].append(LineString(xy))
    outer, inner = rings(groups['outer']), rings(groups['inner'])
    if not outer:
        raise ValueError('Missing outer ring')
    holes = {i: [] for i in range(len(outer))}
    for h in inner:
        eligible = [i for i, o in enumerate(outer) if o.covers(h)]
        if not eligible:
            raise ValueError('Inner ring outside outer')
        holes[min(eligible, key=lambda i: outer[i].area)].append(h)
    return polygonal(make_valid(unary_union([
        o.difference(unary_union(holes[i])) for i, o in enumerate(outer)
    ])))


def query_for(batch):
    clauses = []
    for f in batch:
        g = metric(shape(f['geometry'])).buffer(PADDING_M).envelope
        west, south, east, north = transform(g, GEO.transform, interleaved=False).bounds
        bbox = ','.join(f'{v:.9f}' for v in (south, west, north, east))
        for kind in ('way', 'relation'):
            clauses.extend([f'{kind}["building"]({bbox});',
                            f'{kind}["landuse"="industrial"]({bbox});'])
        clauses.append(f'way["railway"~"^(rail|light_rail|narrow_gauge)$"]({bbox});')
    return '[out:json][timeout:90];\n(\n'+'\n'.join(clauses)+'\n);\nout geom;'


def checkpoint_path(batch, checkpoint_dir):
    query = query_for(batch)
    signature = json.dumps({
        'query': query,
        'ids': [f['properties']['candidate_id'] for f in batch],
        'version': 2,
    }, sort_keys=True)
    return checkpoint_dir / (hashlib.sha256(signature.encode()).hexdigest() + '.json')


def validate_response(response):
    if not isinstance(response, dict) or response.get('remark') or not isinstance(response.get('elements'), list):
        remark = response.get('remark', 'missing elements') if isinstance(response, dict) else 'invalid response'
        raise RuntimeError(f'Incomplete Overpass response: {remark}')
    for e in response['elements']:
        if not isinstance(e, dict) or e.get('type') not in ('way', 'relation') or not isinstance(e.get('id'), int):
            raise RuntimeError('Invalid OSM element in response')
    return response


def run_overpass(query):
    # Use an independent public instance rather than repeatedly hitting the
    # server that timed out. A single sequential request per query.
    endpoint = 'https://overpass.private.coffee/api/interpreter'
    req = Request(endpoint, data=urlencode({'data': query}).encode('utf-8'),
                  headers={'User-Agent': 'HeatHarvest-RH39/1.0',
                           'Accept': 'application/json'})
    with urlopen(req, timeout=120) as response:
        return json.load(response)


class IncompleteDownload(RuntimeError):
    pass


def fetch_batch(batch, checkpoint_dir, run_overpass, failures):
    path = checkpoint_path(batch, checkpoint_dir)
    ids = ', '.join(f['properties']['candidate_id'] for f in batch)
    if path.exists():
        try:
            response = validate_response(load(path))
        except (OSError, ValueError, RuntimeError) as ex:
            print(f'Invalid checkpoint for {ids}: {ex}; downloading again.', flush=True)
        else:
            print(f'  Reusing checkpoint: {ids}', flush=True)
            return [response]
    if len(batch) > 1 and any(checkpoint_path([f], checkpoint_dir).exists() for f in batch):
        return [r for f in batch for r in fetch_batch([f], checkpoint_dir, run_overpass, failures)]
    try:
        response = validate_response(run_overpass(query_for(batch)))
    except HTTPError as ex:
        if ex.code in (403, 429):
            raise IncompleteDownload(f'Overpass returned HTTP {ex.code}; stopping to respect server limits. Completed checkpoints remain saved.') from ex
        if ex.code not in (500, 502, 503, 504):
            raise
        print(f'  Request failed for {ids}: {ex}', flush=True)
        time.sleep(10)
    except (URLError, TimeoutError, RuntimeError, OSError, ValueError) as ex:
        print(f'  Request failed for {ids}: {ex}', flush=True)
        time.sleep(10)
    else:
        tmp = path.with_suffix('.tmp')
        save(tmp, response)
        tmp.replace(path)
        print(f'  Saved checkpoint: {ids} ({len(response["elements"])} objects)', flush=True)
        time.sleep(2)
        return [response]
    if len(batch) > 1:
        print('  Trying each site separately.', flush=True)
        return [r for f in batch for r in fetch_batch([f], checkpoint_dir, run_overpass, failures)]
    failures.append(ids)
    print(f'  Deferred: {ids}; continuing with other sites.', flush=True)
    return []


def fetch(sites, checkpoint_dir):
    sites = sorted(sites, key=lambda f: f['properties']['candidate_id'])
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    unique, timestamps, issues, failures = {}, [], [], []
    n_batches = (len(sites) + BATCH_SIZE - 1) // BATCH_SIZE
    for offset in range(0, len(sites), BATCH_SIZE):
        batch = sites[offset:offset+BATCH_SIZE]
        print(f'Requesting OSM infrastructure, batch {offset//BATCH_SIZE+1}/{n_batches}...', flush=True)
        for response in fetch_batch(batch, checkpoint_dir, run_overpass, failures):
            timestamps.append(response.get('osm3s', {}).get('timestamp_osm_base'))
            for e in response['elements']:
                unique[f'{e["type"]}/{e["id"]}'] = e
    if failures:
        raise IncompleteDownload(
            f"Missing infrastructure data for {len(failures)} sites: {', '.join(failures)}. "
            f"Checkpoints saved in {checkpoint_dir}. Rerun to resume. "
            "No new screening outputs produced.")
    features = []
    for key, e in sorted(unique.items()):
        tags = e.get('tags', {})
        try:
            if e['type'] == 'way' and tags.get('railway') in RAIL:
                g = LineString(coords(e.get('geometry', [])))
            else:
                if tags.get('area') == 'no' or (tags.get('building') == 'no' and tags.get('landuse') != 'industrial'):
                    continue
                g = osm_polygon(e)
            if g.is_empty or not g.is_valid:
                raise ValueError('Empty or invalid geometry')
            features.append({'type':'Feature', 'geometry':mapping(g), 'properties':{**tags,'@id':key}})
        except (ValueError, KeyError, TypeError) as ex:
            issues.append({'osm_id':key,'reason':str(ex)})
    return {'type':'FeatureCollection','features':features,
            'attribution':'© OpenStreetMap contributors, ODbL 1.0',
            'source_timestamps':timestamps,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
            'queried_candidate_ids':[f['properties']['candidate_id'] for f in sites],
            'query_padding_m':PADDING_M,'geometry_errors':issues}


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
    ap.add_argument('--checkpoint-dir', type=Path, default=None, help='Directory of completed Overpass batches; defaults beside cache')
    ap.add_argument('--reuse-cache', action='store_true', help='Reuse previous infrastructure query for exactly the same candidate IDs')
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
    import csv
    with (ROOT/'data/pilot/facilities.csv').open(encoding='utf-8-sig', newline='') as file:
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
    if args.reuse_cache:
        infrastructure = load(args.cache)
        if set(infrastructure.get('queried_candidate_ids', [])) != {f['properties']['candidate_id'] for f in sites}:
            raise ValueError('Cache candidate IDs do not match')
    else:
        checkpoint_dir = args.checkpoint_dir or args.cache.with_name(args.cache.stem + "_checkpoints")
        try:
            infrastructure = fetch(sites, checkpoint_dir)
        except IncompleteDownload as ex:
            print(f"\nINCOMPLETE: {ex}", flush=True)
            raise SystemExit(2) from None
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
                 infrastructure_source='OpenStreetMap via Overpass API (cached batches and Private.coffee instance) and supplied pilot perimeters',
                 infrastructure_source_timestamps=infrastructure.get('source_timestamps'),
                 infrastructure_method='EPSG:32635; union polygon intersections and interior line intersections excluding exact boundary; 5m inward diagnostic only',
                 infrastructure_coverage_limitations='OSM completeness unknown; only selected road/rail classes; bbox queries may miss enclosing polygons; not legal setbacks; ANAR and visual review still pending')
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
