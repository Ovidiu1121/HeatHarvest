"""RH-39: protected-area screening, using the supplied Romanian GIS archives."""
import argparse
import json
import math
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import fiona
from pyproj import CRS, Transformer
from shapely import make_valid, transform
from shapely.geometry import Polygon, shape, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data' / 'pilot' / 'land_screening'
SOURCE_URL = 'https://mmediu.ro/portal-gis/date-spatiale/arii-naturale-protejate-de-interes-national-si-international/'
TARGET = CRS.from_epsg(3844)
PAD_M = 40000


def project(g, src):
    tr = Transformer.from_crs(src, TARGET, always_xy=True)
    return transform(g, tr.transform, interleaved=False)


def polygons(g):
    if g.is_empty:
        return Polygon()
    if g.geom_type in ('Polygon', 'MultiPolygon'):
        return g
    return unary_union([polygons(p) for p in g.geoms]) if hasattr(g, 'geoms') else Polygon()


def load_layer(archive, stem, bbox, natura):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if PurePosixPath(n).stem.lower() == stem.lower() and PurePosixPath(n).suffix.lower() in {'.shp','.shx','.dbf','.prj','.cpg'}]
        parts = {PurePosixPath(n).suffix.lower(): n for n in names}
        if not {'.shp','.shx','.dbf','.prj'} <= parts.keys():
            raise ValueError(f'Missing shapefile components: {archive}')
        for suffix, name in parts.items():
            (Path(tmp) / (stem + suffix)).write_bytes(z.read(name))
        result = []
        with fiona.open(Path(tmp) / (stem + '.shp')) as layer:
            if not layer.crs:
                raise ValueError(f'Missing CRS: {archive}')
            src = CRS.from_user_input(layer.crs)
            if src != TARGET:
                raise ValueError(f'Unexpected CRS {src}; expected EPSG:3844')
            if not {'localId','text'} <= set(layer.schema['properties']):
                raise ValueError(f'Unexpected attributes: {archive}')
            for row in layer.filter(bbox=bbox):
                if not row['geometry']:
                    raise ValueError(f'Missing geometry in {archive}: {row.id}')
                g = polygons(make_valid(shape(row['geometry'])))
                if g.is_empty:
                    raise ValueError(f'No polygon in {archive}: {row.id}')
                p = row['properties']
                result.append((g, p['localId'], p['text'], natura))
        return result


def evaluate(g, records):
    intersections, n2k_intersections, codes, names, distances = [], [], set(), set(), []
    for pg, code, name, natura in records:
        distance = g.distance(pg)
        distances.append((distance, code))
        if distance == 0:
            part = g.intersection(pg)
            if part.area > 0:
                intersections.append(part)
                if natura:
                    n2k_intersections.append(part)
                if code: codes.add(code)
                if name: names.add(name)
    overlap = unary_union(intersections).area
    n2k = unary_union(n2k_intersections).area
    nearest = min((d for d, _ in distances), default=math.inf)
    nearest_codes = sorted({c for d,c in distances if c and abs(d-nearest) <= 0.01})
    nearest_known = nearest < PAD_M
    passed = overlap == 0
    return {
        'protected_area_overlap_ha': overlap / 10000,
        'protected_area_overlap_pct': 100 * overlap / g.area,
        'natura2000_overlap_ha': n2k / 10000,
        'natura2000_overlap_pct': 100 * n2k / g.area,
        'protected_area_codes': sorted(codes),
        'protected_area_names': sorted(names),
        'nearest_protected_area_m': nearest if nearest_known else None,
        'nearest_protected_area_codes': nearest_codes if nearest_known else [],
        'protected_area_screening_pass': passed,
        'environmental_status': 'no_overlap_in_supplied_protected_area_layers' if passed else 'protected_area_overlap_review_required',
    }


def run(input_path, protected, natura, output_dir, evaluate_all=False):
    data = json.loads(Path(input_path).read_text(encoding='utf-8'))
    features = data['features']
    selected = [(f, project(shape(f['geometry']), 4326)) for f in features if evaluate_all or f['properties'].get('road_terrain_screening_pass') is True]
    if not selected:
        raise ValueError('No road and terrain candidates found')
    if any(not g.is_valid or g.is_empty or g.area <= 0 for _,g in selected):
        raise ValueError('Invalid candidate geometry after projection')
    bounds = unary_union([g for _,g in selected]).bounds
    bbox = (bounds[0]-PAD_M,bounds[1]-PAD_M,bounds[2]+PAD_M,bounds[3]+PAD_M)
    national_records = load_layer(protected, 'ARII_PROTEJATE_EPSG_3844', bbox, False)
    natura_records = load_layer(natura, 'Limite_N2k', bbox, True)
    records = national_records + natura_records
    if not national_records or not natura_records:
        raise ValueError('A protected layer returned no local features; check input archive and CRS')
    shortlist = []
    for f in features:
        p = f['properties']
        p.update(protected_area_screening_pass=None, road_terrain_protected_screening_pass=None, environmental_status='not_evaluated_previous_screening')
    for f,g in selected:
        p = f['properties']
        p.update(evaluate(g,records))
        p.update({
            'protected_area_source': 'Ministerul Mediului, Limite_arii_naturale_protejate.zip and Limite_N2k.zip (Limite_N2k_2024)',
            'protected_area_source_url': SOURCE_URL,
            'protected_area_method': 'Polygon intersection with union of protected geometries and minimum polygon distance in EPSG:3844; 40 km padded study bounding box; overlapping designations counted once; nearest reported only within 40 km.',
            'road_terrain_protected_screening_pass': p.get('road_terrain_screening_pass') is True and p['protected_area_screening_pass'],
        })
        if p['road_terrain_protected_screening_pass']:
            shortlist.append(f)
        else:
            print('Review:', p.get('candidate_id',p.get('site_id')), f"overlap={p['protected_area_overlap_ha']:.4f} ha", p['protected_area_codes'])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    for name, collection in [('osm_land_protected_results.geojson',features),('osm_land_protected_shortlist.geojson',shortlist)]:
        (output_dir/name).write_text(json.dumps({**data,'features':collection},indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
    print('\n========== PROTECTED AREA SCREENING ==========')
    print('Total candidates:',len(features))
    print('Evaluated candidates:',len(selected))
    print('Protected-layer features in study window:',len(national_records))
    print('Natura 2000 features in study window:',len(natura_records))
    print('No positive-area overlap:',sum(f['properties']['protected_area_screening_pass'] for f,_ in selected))
    print('Overlap review required:',sum(not f['properties']['protected_area_screening_pass'] for f,_ in selected))
    print('Combined shortlist:',len(shortlist))
    print('Not evaluated:',len(features)-len(selected))
    print('Saved: osm_land_protected_results.geojson')
    print('Saved: osm_land_protected_shortlist.geojson')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--protected',type=Path,required=True)
    parser.add_argument('--natura',type=Path,required=True)
    parser.add_argument('--input',type=Path,default=DATA/'osm_land_road_terrain_results.geojson')
    parser.add_argument('--output-dir',type=Path,default=DATA)
    args = parser.parse_args()
    run(args.input,args.protected,args.natura,args.output_dir)


if __name__ == '__main__':
    main()
