"""Integrate RH-39 automated screening and visual evidence without granting clearance."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / 'data' / 'pilot' / 'land_screening'
AUTO_TIERS = {'preliminary_priority', 'infrastructure_review_required',
              'hydrography_review_required', 'not_evaluated_infrastructure'}
FAVORABLE = {'preliminary_favorable', 'preliminary_favorable_with_linear_feature'}
PRIORITY = {'priority_recent_visual_review', 'priority_historical_reference_only'}


def read_reviews(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        required = {'candidate_id', 'current_tier', 'current_review_date',
                    'current_sentinel2_review', 'current_anar_f100_review',
                    'current_review_notes', 'review_action'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('Missing review CSV columns: ' + str(required - set(reader.fieldnames or [])))
        result = {}
        for row in reader:
            key = row['candidate_id']
            if not key or key in result:
                raise ValueError(f'Empty or duplicate review ID: {key}')
            result[key] = row
        return result


def integrate(data, reviews):
    features = data['features']
    ids = [f['properties']['candidate_id'] for f in features]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate candidate IDs in input')
    expected = {f['properties']['candidate_id'] for f in features
                if f['properties']['hydro_adjusted_tier'] != 'not_evaluated_infrastructure'}
    if set(reviews) != expected:
        raise ValueError(f'Review queue mismatch. Missing: {sorted(expected-set(reviews))}; unexpected: {sorted(set(reviews)-expected)}')
    counts = Counter()
    for f in features:
        p = f['properties']
        key = p['candidate_id']
        auto = p['hydro_adjusted_tier']
        if auto not in AUTO_TIERS:
            raise ValueError(f'Unknown automated tier for {key}: {auto}')
        r = reviews.get(key)
        hist = p.get('historical_review_reference') or {}
        current = None
        if r:
            if r['current_tier'] != auto:
                raise ValueError(f'Stale review tier for {key}: {r["current_tier"]} vs {auto}')
            vals = [r[k].strip() for k in ('current_review_date', 'current_sentinel2_review',
                                           'current_anar_f100_review', 'current_review_notes')]
            if any(vals) and not all(vals):
                raise ValueError(f'Incomplete current review for {key}')
            if all(vals):
                current = dict(zip(('review_date', 'sentinel2_review', 'anar_f100_review_as_recorded', 'notes'), vals))
                # Some screenshots showed a collapsed menu, not explicit F100 settings.
                notes = vals[3].lower()
                current['anar_f100_layer_confirmation'] = ('assumed_not_explicitly_visible' if 'assumed' in notes else 'recorded_explicit')
                current['anar_exact_polygon_overlay'] = False
                current['anar_model_coverage_confirmed'] = False
        if auto != 'preliminary_priority':
            final = auto
        elif current:
            if current['sentinel2_review'] == 'additional_review_required':
                final = 'visual_additional_review_required'
            elif (current['sentinel2_review'] in FAVORABLE and
                  current['anar_f100_review_as_recorded'] == 'no_visible_overlap_not_clearance'):
                final = 'priority_recent_visual_review'
            else:
                final = 'visual_additional_review_required'
        elif (hist.get('geometry_iou_pct', 0) >= 99 and
              hist.get('historical_final_preliminary_status') == 'priority_preliminary_candidate' and
              hist.get('historical_anar_f100_review') == 'no_visible_overlap'):
            final = 'priority_historical_reference_only'
        else:
            final = 'visual_review_pending'
        p['final_preliminary_tier'] = final
        p['final_preliminary_priority'] = final in PRIORITY
        p['current_visual_review_evidence'] = current
        p['manual_review_current_status'] = 'observations_recorded' if current else ('not_performed' if r else 'not_in_review_queue')
        p['historical_reference_reused_for_priority'] = final == 'priority_historical_reference_only'
        p['electrical_network_automated_screening'] = 'not_evaluated'
        p['final_clearance_status'] = 'not_assessed_no_legal_engineering_or_flood_clearance'
        counts[final] += 1
    return counts


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def subset(data, predicate):
    return {**data, 'features': [f for f in data['features'] if predicate(f['properties'])]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=BASE/'osm_land_hydrography_results.geojson')
    parser.add_argument('--reviews', type=Path, default=BASE/'osm_land_manual_review_queue.csv')
    parser.add_argument('--output-dir', type=Path, default=BASE)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding='utf-8'))
    reviews = read_reviews(args.reviews)
    counts = integrate(data, reviews)
    data['final_screening'] = {'counts': dict(sorted(counts.items())), 'historical_iou_threshold_pct': 99,
        'priority_is_not_clearance': True, 'electrical_network_automated_screening': 'not_evaluated',
        'anar_review_limitations': 'Approximate visual comparison only; no exact parcel overlay or confirmed model coverage.',
        'historical_reference_limitations': 'Historical observations only; current geometry not visually reconfirmed.'}
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    files = {'osm_land_final_results.geojson': data,
             'osm_land_final_shortlist.geojson': subset(data, lambda p: p['final_preliminary_priority']),
             'osm_land_final_review.geojson': subset(data, lambda p: p['hydro_adjusted_tier'] != 'not_evaluated_infrastructure' and not p['final_preliminary_priority'])}
    for name, obj in files.items():
        write_json(out/name, obj)
    print('========== FINAL PRELIMINARY LAND SCREENING ==========')
    print(f'Total candidates: {len(data["features"])}')
    for key, count in sorted(counts.items()):
        print(f'{key}: {count}')
    print(f'Preliminary priority total: {len(files["osm_land_final_shortlist.geojson"]["features"])}')
    print('Current visual observations:', sum(f['properties']['current_visual_review_evidence'] is not None for f in data['features']))
    print('Electrical network automated screening: not evaluated')
    for name in files:
        print('Saved:', name)


if __name__ == '__main__':
    main()
