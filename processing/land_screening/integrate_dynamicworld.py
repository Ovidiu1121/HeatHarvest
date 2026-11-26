"""Join Dynamic World V2 export to the full RH-39 WorldCover dataset."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / 'data' / 'pilot' / 'land_screening'
CSV_NAME = 'RH39_Pilot_DynamicWorld_V2_71_Results.csv'
AREA_FIELDS = ('total_ha', 'observed_ha', 'open_ha', 'other_ha', 'uncertain_ha',
               'insufficient_ha', 'built_signal_ha', 'old_valid_ha')
PCT_FIELDS = ('observation_coverage_pct', 'open_pct', 'open_observed_pct',
              'other_pct', 'uncertain_pct', 'insufficient_pct', 'built_signal_pct',
              'old_coverage_pct', 'new_coverage_pct')
INT_FIELDS = ('dw_screening_pass', 'dw_min_open_pct', 'dw_min_grouped_coverage_pct',
              'dw_max_built_signal_pct', 'dw_min_observations')
FLOAT_FIELDS = ('dw_group_probability_threshold', 'dw_built_probability_threshold')
TEXT_FIELDS = ('dw_screening_status', 'dw_start', 'dw_end_exclusive', 'dw_method',
               'dw_source', 'dw_license', 'dw_attribution')
EXPECTED = {'dw_min_open_pct': 70, 'dw_min_grouped_coverage_pct': 70,
            'dw_max_built_signal_pct': 5, 'dw_min_observations': 3,
            'dw_group_probability_threshold': 0.6, 'dw_built_probability_threshold': 0.5,
            'dw_start': '2026-04-01', 'dw_end_exclusive': '2026-11-25',
            'dw_method': 'Grouped mean probabilities V2',
            'dw_source': 'GOOGLE/DYNAMICWORLD/V1', 'dw_license': 'CC BY 4.0'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-7)


def load_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        reader = csv.DictReader(file)
        required = {'candidate_id', 'area_ha', 'landuse', *AREA_FIELDS,
                    *PCT_FIELDS, *INT_FIELDS, *FLOAT_FIELDS, *TEXT_FIELDS}
        require(required <= set(reader.fieldnames or []), 'Missing CSV columns')
        rows = {}
        for row in reader:
            cid = row['candidate_id']
            require(bool(cid) and cid not in rows, f'Invalid or duplicate CSV ID: {cid}')
            rows[cid] = row
    return rows


def parse_metrics(row, props):
    cid = row['candidate_id']
    require(row['landuse'] == props['landuse'], f'Landuse mismatch: {cid}')
    require(math.isclose(float(row['area_ha']), float(props['area_ha']),
                         rel_tol=0, abs_tol=0.0001), f'Area mismatch: {cid}')
    m = {}
    for key in (*AREA_FIELDS, *PCT_FIELDS, *FLOAT_FIELDS):
        if key == 'open_observed_pct' and not row[key].strip():
            m[key] = None
            continue
        value = float(row[key])
        require(math.isfinite(value) and value >= -1e-8, f'Invalid numeric value: {cid} {key}')
        m[key] = value
    for key in INT_FIELDS:
        value = float(row[key])
        require(value.is_integer(), f'Invalid integer: {cid} {key}')
        m[key] = int(value)
    m.update({key: row[key] for key in TEXT_FIELDS})
    for key, expected in EXPECTED.items():
        require(m[key] == expected, f'Method mismatch: {cid} {key}')
    total = m['total_ha']
    observed = m['observed_ha']
    require(total > 0, f'Empty rasterized area: {cid}')
    require(close(total, observed + m['insufficient_ha']), f'Observation partition mismatch: {cid}')
    require(close(observed, m['open_ha'] + m['other_ha'] + m['uncertain_ha']),
            f'Grouped area partition mismatch: {cid}')
    for key in ('built_signal_ha', 'old_valid_ha'):
        require(m[key] <= observed + 1e-7, f'Area exceeds observed: {cid} {key}')
    expected_pcts = {
        'observation_coverage_pct': observed / total * 100,
        'open_pct': m['open_ha'] / total * 100,
        'other_pct': m['other_ha'] / total * 100,
        'uncertain_pct': m['uncertain_ha'] / total * 100,
        'insufficient_pct': m['insufficient_ha'] / total * 100,
        'built_signal_pct': m['built_signal_ha'] / total * 100,
        'old_coverage_pct': m['old_valid_ha'] / total * 100,
        'new_coverage_pct': (m['open_ha'] + m['other_ha']) / total * 100,
    }
    if observed > 0:
        expected_pcts['open_observed_pct'] = m['open_ha'] / observed * 100
    else:
        require(m['open_observed_pct'] is None, f'Expected null observed percentage: {cid}')
    for key, expected in expected_pcts.items():
        require(m[key] is not None and close(m[key], expected) and m[key] <= 100.000001,
                f'Percentage mismatch: {cid} {key}')
    flags = []
    if m['open_pct'] < 70:
        flags.append('open_area_below_threshold')
    if m['new_coverage_pct'] < 70:
        flags.append('grouped_coverage_below_threshold')
    if m['built_signal_pct'] > 5:
        flags.append('built_signal_above_threshold')
    passed = not flags
    status = 'dynamicworld_preliminary_pass' if passed else 'dynamicworld_review_required'
    require(m['dw_screening_pass'] == int(passed) and m['dw_screening_status'] == status,
            f'Classification mismatch: {cid}')
    m['dw_review_flags'] = flags
    return m


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', type=Path, default=DATA_DIR)
    args = parser.parse_args()
    directory = args.data_dir
    source = json.loads((directory / 'osm_land_worldcover_results.geojson').read_text(encoding='utf-8'))
    rows = load_rows(directory / CSV_NAME)
    features = source['features']
    ids = [f['properties']['candidate_id'] for f in features]
    require(len(ids) == len(set(ids)), 'Duplicate GeoJSON IDs')
    eligible = {f['properties']['candidate_id'] for f in features
                if f['properties']['wc_shortlist_pass'] == 1}
    require(set(rows) == eligible, f'CSV/WorldCover shortlist mismatch: missing {len(eligible-set(rows))}, extra {len(set(rows)-eligible)}')
    counts = Counter()
    for feature in features:
        props = feature['properties']
        cid = props['candidate_id']
        if cid in rows:
            metrics = parse_metrics(rows[cid], props)
            # Never silently overwrite earlier screening attributes.
            require(not (set(metrics) & set(props)), f'Dynamic World property collision: {cid}')
            props.update(metrics)
            props['dw_evaluated'] = True
            counts.update(metrics['dw_review_flags'])
        else:
            require(not ({'dw_screening_pass', 'dw_screening_status', 'dw_evaluated', 'dw_review_flags'} & set(props)),
                    f'Dynamic World property collision: {cid}')
            props.update(dw_evaluated=False, dw_screening_pass=None,
                         dw_screening_status='not_evaluated_worldcover_not_shortlisted', dw_review_flags=None)
    shortlist = [f for f in features if f['properties']['dw_screening_pass'] == 1]
    review = [f for f in features if f['properties']['dw_evaluated'] and f['properties']['dw_screening_pass'] == 0]
    for name, subset in (
        ('osm_land_dynamicworld_results.geojson', features),
        ('osm_land_dynamicworld_shortlist.geojson', shortlist),
    ):
        (directory / name).write_text(json.dumps({**source, 'features': subset}, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print('========== DYNAMIC WORLD INTEGRATION ==========')
    print(f'Total candidates: {len(features)}')
    print(f'WorldCover shortlist: {len(eligible)}')
    print(f'Matched Dynamic World IDs: {len(rows)}')
    print(f'Dynamic World shortlist: {len(shortlist)}')
    print(f'Additional review required: {len(review)}')
    print(f'Not evaluated by Dynamic World: {len(features)-len(rows)}')
    print(f'Open area below threshold: {counts["open_area_below_threshold"]}')
    print(f'Grouped coverage below threshold: {counts["grouped_coverage_below_threshold"]}')
    print(f'Built signal above threshold: {counts["built_signal_above_threshold"]}')
    print('Validation errors: 0')
    print('Saved: osm_land_dynamicworld_results.geojson')
    print('Saved: osm_land_dynamicworld_shortlist.geojson')


if __name__ == '__main__':
    main()
