"""RH-39 local hydrography screening. Mapped water is not a legal flood clearance."""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import fiona
from pyproj import Transformer
from shapely import STRtree, make_valid, transform
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/pilot/land_screening'
CRS = 'EPSG:32635'
TO_METRIC = Transformer.from_crs(4326, CRS, always_xy=True)
TO_GEO = Transformer.from_crs(CRS, 4326, always_xy=True)
RADIUS = 1000.0
EPS = 1e-6
LAYERS = {'waterways': 'gis_osm_waterways_free', 'water_areas': 'gis_osm_water_a_free'}
TIERS = {'preliminary_priority', 'infrastructure_review_required', 'not_evaluated_infrastructure'}


def project(g, transformer):
    return transform(g, transformer.transform, interleaved=False)


def parts_of(g, kinds):
    if g.geom_type in kinds:
        return [g] if not g.is_empty else []
    if hasattr(g, 'geoms'):
        return [p for sub in g.geoms for p in parts_of(sub, kinds)]
    return []


def read_layer(gpkg, kind, name, window):
    rows = []
    with fiona.open(str(gpkg), layer=name) as src:
        if not src.crs:
            raise ValueError(f'Missing CRS: {name}')
        if not {'osm_id', 'fclass'}.issubset(src.schema['properties']):
            raise ValueError(f'Missing expected OSM attributes: {name}')
        to_layer = Transformer.from_crs(CRS, src.crs, always_xy=True)
        to_metric = Transformer.from_crs(src.crs, CRS, always_xy=True)
        bbox = to_layer.transform_bounds(*window.bounds, densify_pts=41)
        kinds = {'LineString', 'MultiLineString'} if kind == 'waterways' else {'Polygon', 'MultiPolygon'}
        for row in src.filter(bbox=bbox):
            p = dict(row.properties)
            identifier = f'{name}:{p.get("osm_id")}:{row.id}'
            if row.geometry is None:
                raise ValueError(f'Missing geometry: {identifier}; no screening export')
            g = project(shape(row.geometry), to_metric)
            if not g.is_valid:
                g = make_valid(g)
            g = unary_union(parts_of(g, kinds))
            if g.is_empty or not g.is_valid:
                raise ValueError(f'Invalid geometry: {identifier}; no screening export')
            if g.intersects(window):
                rows.append((g, {'source_id': identifier, 'osm_id': str(p.get('osm_id')),
                                 'fclass': p.get('fclass'), 'name': p.get('name'),
                                 'source_layer': name, 'hydro_kind': kind}))
    return rows


class Index:
    def __init__(self, rows):
        self.rows = rows
        self.tree = STRtree([g for g, _ in rows])

    def measure(self, site, linear):
        parts, contacts, interior = [], [], []
        for i in self.tree.query(site, predicate='intersects'):
            g, p = self.rows[i]
            contacts.append(p)
            part = g.intersection(site)
            if linear:
                part = part.difference(site.boundary)
            value = part.length if linear else part.area
            if value > EPS:
                parts.append(part)
                interior.append(p)
        merged = unary_union(parts)
        value = merged.length if linear else merged.area
        distance, nearest = None, []
        if self.rows:
            ids, distances = self.tree.query_nearest(site, max_distance=RADIUS, return_distance=True)
            if len(ids):
                distance = float(min(distances))
                nearest = [self.rows[i][1] for i in ids]
        return value, contacts, interior, distance, nearest


def ids(tags):
    return sorted({p['source_id'] for p in tags})


def names(tags):
    return sorted({p['name'] for p in tags if p.get('name')})


def classes(tags):
    return sorted({p['fclass'] for p in tags if p.get('fclass')})


def evaluate(site, indexes, tier):
    out, flags = {}, []
    for kind, idx in indexes.items():
        linear = kind == 'waterways'
        value, contacts, interior, distance, nearest = idx.measure(site, linear)
        prefix = 'hydro_' + kind
        out[prefix + ('_inside_m' if linear else '_overlap_m2')] = round(value, 3)
        if not linear:
            out[prefix + '_overlap_pct'] = round(100 * value / site.area, 6)
        out[prefix + '_contact_ids'] = ids(contacts)
        out[prefix + '_interior_ids'] = ids(interior)
        out[prefix + '_contact_names'] = names(contacts)
        out[prefix + '_contact_classes'] = classes(contacts)
        out[prefix + '_nearest_m'] = None if distance is None else round(distance, 3)
        out[prefix + '_nearest_ids'] = ids(nearest)
        out[prefix + '_nearest_names'] = names(nearest)
        if value > EPS:
            flags.append(kind + '_interior_intersection')
        elif contacts:
            flags.append(kind + '_boundary_or_point_contact')
    out.update(hydro_evaluated=True, hydro_review_flags=flags,
               hydro_screening_status='mapped_water_review_required' if flags else 'no_mapped_water_contact_detected',
               hydro_adjusted_tier=('hydrography_review_required' if flags and tier == 'preliminary_priority' else tier))
    return out


def save(path, obj):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    temp.replace(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--gpkg', required=True, type=Path)
    ap.add_argument('--input', type=Path, default=DATA/'osm_land_review_reference_results.geojson')
    ap.add_argument('--output-dir', type=Path, default=DATA)
    args = ap.parse_args()
    data = json.loads(args.input.read_text(encoding='utf-8'))
    features = data['features']
    keys = [f['properties']['candidate_id'] for f in features]
    if len(set(keys)) != len(keys):
        raise ValueError('Duplicate candidate IDs')
    sites = []
    for f in features:
        p = f['properties']
        tier = p.get('facility_association_tier')
        if tier not in TIERS or (p.get('infrastructure_evaluated') is True) != (tier != 'not_evaluated_infrastructure'):
            raise ValueError(f'Unexpected screening state: {p["candidate_id"]}')
        if tier == 'not_evaluated_infrastructure':
            continue
        site = project(shape(f['geometry']), TO_METRIC)
        if not site.is_valid or site.is_empty or site.area <= 0:
            raise ValueError(f'Invalid candidate: {p["candidate_id"]}')
        sites.append((f, site))
    if not sites:
        raise ValueError('No candidates eligible for hydrographic screening')
    if not args.gpkg.is_file():
        raise FileNotFoundError(args.gpkg)
    layers = fiona.listlayers(str(args.gpkg))
    if not set(LAYERS.values()).issubset(layers):
        raise ValueError(f'Missing hydrography layers: {set(LAYERS.values()) - set(layers)}')
    # Buffer a little beyond the reporting radius to avoid discretization at the edge.
    window = unary_union([site.buffer(RADIUS + 2) for _, site in sites])
    indexes, source_features = {}, []
    for kind, name in LAYERS.items():
        print(f'Reading local layer: {name}...', flush=True)
        rows = read_layer(args.gpkg, kind, name, window)
        indexes[kind] = Index(rows)
        for g, p in rows:
            source_features.append({'type': 'Feature', 'geometry': mapping(project(g, TO_GEO)), 'properties': p})
        print(f'  Local objects retained: {len(rows)}', flush=True)
    metadata = {'source': 'OpenStreetMap via Geofabrik free GIS GeoPackage',
                'attribution': '© OpenStreetMap contributors, ODbL 1.0; Geofabrik',
                'source_file': args.gpkg.name, 'source_size_bytes': args.gpkg.stat().st_size,
                'processed_at_utc': datetime.now(timezone.utc).isoformat(), 'layers': LAYERS,
                'crs': CRS, 'nearest_search_radius_m': RADIUS,
                'method': 'Union of interior line intersections excluding exact boundary and union of polygon overlaps; any mapped contact flagged; proximity informational only.',
                'limitations': 'OSM/Geofabrik completeness and snapshot date unknown; null distance means no mapped feature found within search radius, not absence of water. No legal setbacks or flood clearance; manual ANAR review required.'}
    evaluated = {f['properties']['candidate_id']: evaluate(site, indexes, f['properties']['facility_association_tier']) for f, site in sites}
    fields = sorted(set().union(*(p.keys() for p in evaluated.values())))
    for f in features:
        p = f['properties']
        result = evaluated.get(p['candidate_id'])
        if result is None:
            result = dict.fromkeys(fields)
            result.update(hydro_evaluated=False, hydro_screening_status='not_evaluated', hydro_adjusted_tier=p['facility_association_tier'])
        p.update(result)
        if p['hydro_evaluated']:
            p.update(hydro_source=metadata['source'], hydro_source_file=args.gpkg.name, hydro_nearest_search_radius_m=RADIUS)
            if p['hydro_review_flags']:
                print(f'Review: {p["candidate_id"]} {p["hydro_review_flags"]}; names={p["hydro_waterways_contact_names"] + p["hydro_water_areas_contact_names"]}')
    data['hydrography_screening'] = metadata
    shortlist = [f for f in features if f['properties']['hydro_adjusted_tier'] == 'preliminary_priority']
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    save(out/'osm_pilot_hydrography.geojson', {'type': 'FeatureCollection', 'features': source_features, 'hydrography_screening': metadata})
    save(out/'osm_land_hydrography_results.geojson', data)
    save(out/'osm_land_hydrography_shortlist.geojson', {**data, 'features': shortlist})
    csv_fields = ['candidate_id', 'facility_association_tier', 'manual_review_action'] + fields
    with (out/'osm_land_hydrography_review.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=csv_fields)
        writer.writeheader()
        for f, _ in sites:
            p = f['properties']
            writer.writerow({k: json.dumps(p.get(k), ensure_ascii=False) if isinstance(p.get(k), list) else p.get(k) for k in csv_fields})
    counts = Counter(f['properties']['hydro_adjusted_tier'] for f in features)
    flagged = sum(bool(p['hydro_review_flags']) for p in evaluated.values())
    print('\n========== HYDROGRAPHY SCREENING ==========')
    print(f'Total candidates: {len(features)}')
    print(f'Evaluated candidates: {len(sites)}')
    print(f'Water contact review required: {flagged}')
    print(f'No mapped water contact: {len(sites)-flagged}')
    print(f'Priority candidates moved to hydrography review: {counts["hydrography_review_required"]}')
    print(f'Preliminary priority remaining: {len(shortlist)}')
    print(f'Not evaluated: {len(features)-len(sites)}')
    for name in ('osm_pilot_hydrography.geojson', 'osm_land_hydrography_results.geojson', 'osm_land_hydrography_shortlist.geojson', 'osm_land_hydrography_review.csv'):
        print('Saved:', name)


if __name__ == '__main__':
    main()
