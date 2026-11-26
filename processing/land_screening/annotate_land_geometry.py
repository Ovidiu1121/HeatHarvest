import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / 'data' / 'pilot' / 'land_screening'
LARGE_AREA_HA = 100
CLASSIFICATIONS = {'potential_duplicate', 'near_containment', 'partial_overlap'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    folder = args.data_dir
    input_path = folder / 'osm_land_prepared.geojson'
    overlap_path = folder / 'osm_land_overlap_report.csv'
    output_path = folder / 'osm_land_geometry_review.geojson'

    data = json.loads(input_path.read_text(encoding='utf-8'))
    features = data['features']
    ids = [f['properties']['candidate_id'] for f in features]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate candidate IDs in prepared file')
    known_ids = set(ids)
    counts = defaultdict(Counter)
    seen_pairs = set()
    with overlap_path.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.DictReader(file):
            a, b = row['candidate_a'], row['candidate_b']
            classification = row['classification']
            pair = frozenset((a, b))
            if a == b or not pair <= known_ids or pair in seen_pairs:
                raise ValueError(f'Invalid or repeated overlap pair: {a}, {b}')
            if classification not in CLASSIFICATIONS:
                raise ValueError(f'Unknown overlap classification: {classification}')
            seen_pairs.add(pair)
            counts[a][classification] += 1
            counts[b][classification] += 1

    to_metric = Transformer.from_crs('EPSG:4326', 'EPSG:32635', always_xy=True)
    totals = Counter()
    for feature in features:
        props = feature['properties']
        candidate_id = props['candidate_id']
        geom = shape(feature['geometry'])
        metric = transform(geom, to_metric.transform, interleaved=False)
        if metric.is_empty or not metric.is_valid or metric.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError(f'Invalid polygon: {candidate_id}')
        large = metric.area / 10000 > LARGE_AREA_HA
        multipart = metric.geom_type == 'MultiPolygon'
        overlaps = counts[candidate_id]
        pair_count = sum(overlaps.values())
        flags = []
        if large:
            flags.append('large_polygon')
            totals['large'] += 1
        if multipart:
            flags.append('multipart_geometry')
            totals['multipart'] += 1
        if pair_count:
            flags.append('overlap_detected')
            totals['overlap'] += 1
        if overlaps['potential_duplicate']:
            flags.append('potential_duplicate')
        props.update({
            'large_polygon_flag': int(large),
            'large_polygon_threshold_ha': LARGE_AREA_HA,
            'multipart_flag': int(multipart),
            'polygon_part_count': len(metric.geoms) if multipart else 1,
            'overlap_pair_count': pair_count,
            'near_containment_count': overlaps['near_containment'],
            'partial_overlap_count': overlaps['partial_overlap'],
            'potential_duplicate_count': overlaps['potential_duplicate'],
            'geometry_review_flags': ';'.join(flags),
            'geometry_review_status': 'additional_geometry_review_required' if flags else 'no_geometry_flags_detected'
        })
        totals['flagged' if flags else 'unflagged'] += 1

    output_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('========== GEOMETRY REVIEW ==========')
    print(f'Candidates: {len(features)}')
    print(f'Large polygons (> {LARGE_AREA_HA} ha): {totals["large"]}')
    print(f'Multipart polygons: {totals["multipart"]}')
    print(f'Candidates with overlaps: {totals["overlap"]}')
    print(f'Candidates with geometry flags: {totals["flagged"]}')
    print(f'Candidates without geometry flags: {totals["unflagged"]}')
    print('Candidates removed: 0')
    print(f'Saved: {output_path.name}')


if __name__ == '__main__':
    main()
