"""Join GEE terrain metrics to road results by candidate_id, preserving geometry."""
import argparse
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NUMERIC = ('area_ha', 'elevation_m_min', 'elevation_m_max', 'elevation_m_mean', 'elevation_m_p90', 'slope_deg_min', 'slope_deg_max', 'slope_deg_mean', 'slope_deg_p90', 'terrain_total_ha', 'terrain_valid_ha', 'terrain_coverage_pct', 'slope_le_2_ha', 'slope_le_2_pct', 'slope_le_5_ha', 'slope_le_5_pct', 'slope_gt_10_ha', 'slope_gt_10_pct', 'terrain_screening_pass', 'terrain_min_coverage_pct', 'terrain_min_area_le_5_pct', 'terrain_resolution_m')
TEXT = ('terrain_status', 'terrain_crs', 'slope_unit', 'terrain_source', 'terrain_method')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integrate(data_dir, output_dir):
    data = json.loads((data_dir / 'osm_land_road_results.geojson').read_text(encoding='utf-8-sig'))
    features = data['features']
    by_id = {f['properties']['candidate_id']: f for f in features}
    require(len(by_id) == len(features), 'Duplicate candidate IDs in GeoJSON')
    expected = {i for i, f in by_id.items() if f['properties'].get('dw_screening_pass') == 1}
    rows = {}
    with (data_dir / 'RH39_Pilot_Terrain_31_Results.csv').open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            cid = row['candidate_id']
            require(cid not in rows, f'{cid}: duplicate CSV ID')
            require(cid in expected, f'{cid}: unexpected terrain ID')
            p = by_id[cid]['properties']
            m = {k: float(row[k]) if row[k].strip() else None for k in NUMERIC}
            require(all(v is None or math.isfinite(v) for v in m.values()), f'{cid}: nonfinite value')
            require(math.isclose(m['area_ha'], p['area_ha'], abs_tol=0.0001, rel_tol=0), f'{cid}: area mismatch')
            require(row['landuse'] == p['landuse'], f'{cid}: landuse mismatch')
            require((m['terrain_min_coverage_pct'],m['terrain_min_area_le_5_pct'],m['terrain_resolution_m']) == (95,90,30), f'{cid}: unexpected thresholds or resolution')
            require(row['terrain_crs']=='EPSG:32635' and row['slope_unit']=='degrees' and row['terrain_source']=='COPERNICUS/DEM/GLO30_2024_1', f'{cid}: unexpected terrain metadata')
            total, valid = m['terrain_total_ha'], m['terrain_valid_ha']
            require(total > 0 and 0 <= valid <= total + 1e-6, f'{cid}: invalid areas')
            for a, pct in [('terrain_valid_ha','terrain_coverage_pct'),('slope_le_2_ha','slope_le_2_pct'),('slope_le_5_ha','slope_le_5_pct'),('slope_gt_10_ha','slope_gt_10_pct')]:
                require(0 <= m[a] <= valid+1e-6 and math.isclose(m[pct],100*m[a]/total,abs_tol=1e-6),f'{cid}: inconsistent {pct}')
            require(m['slope_le_2_ha'] <= m['slope_le_5_ha'] + 1e-6 and m['slope_le_5_ha'] + m['slope_gt_10_ha'] <= valid + 1e-6, f'{cid}: inconsistent slope classes')
            for prefix in ('elevation_m','slope_deg'):
                vals = [m[prefix+'_'+s] for s in ('min','max','mean','p90')]
                if valid > 0:
                    require(all(x is not None for x in vals),f'{cid}: missing statistics')
                    lo,hi,mean,p90 = vals
                    require(lo-1e-6<=mean<=hi+1e-6 and lo-1e-6<=p90<=hi+1e-6,f'{cid}: invalid statistics')
                    if prefix=='slope_deg': require(0<=lo<=hi<=90, f'{cid}: slope out of range')
            passed = m['terrain_coverage_pct'] >= 95 and m['slope_le_5_pct'] >= 90
            status = 'insufficient_coverage' if m['terrain_coverage_pct'] < 95 else ('terrain_preliminary_pass' if passed else 'terrain_review_required')
            require(m['terrain_screening_pass']==int(passed) and row['terrain_status']==status,f'{cid}: classification mismatch')
            require(type(p.get('road_screening_within_500m')) is bool, f'{cid}: road screening missing')
            m.pop('area_ha')
            m.update({k:row[k] for k in TEXT})
            for k in ('terrain_screening_pass','terrain_min_coverage_pct','terrain_min_area_le_5_pct','terrain_resolution_m'):
                m[k]=int(m[k])
            rows[cid] = m
    require(set(rows)==expected, 'Missing terrain IDs: '+str(expected-set(rows)))
    shortlist=[]
    for cid,f in by_id.items():
        p=f['properties']
        if cid not in rows:
            p.update(terrain_evaluated=False,terrain_screening_pass=None,terrain_status='not_evaluated',road_terrain_screening_pass=None,road_terrain_review_flags=None)
            continue
        p.update(rows[cid],terrain_evaluated=True)
        flags=[]
        if not p['road_screening_within_500m']: flags.append('road_distance_above_threshold_or_unverified')
        if p['terrain_coverage_pct'] < 95: flags.append('insufficient_terrain_coverage')
        if p['slope_le_5_pct'] < 90: flags.append('slope_area_below_threshold')
        p['road_terrain_screening_pass']=not flags
        p['road_terrain_review_flags']=flags
        if not flags: shortlist.append(f)
    output_dir.mkdir(parents=True,exist_ok=True)
    for name,items in [('osm_land_road_terrain_results.geojson',features),('osm_land_road_terrain_shortlist.geojson',shortlist)]:
        result={**data,'features':items}
        (output_dir/name).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print('========== TERRAIN INTEGRATION ==========')
    print(f'Total candidates: {len(features)}')
    print(f'Matched terrain IDs: {len(rows)}')
    print(f'Road proximity pass: {sum(by_id[i]["properties"]["road_screening_within_500m"] for i in rows)}')
    print(f'Terrain pass: {sum(m["terrain_screening_pass"] for m in rows.values())}')
    print(f'Combined road and terrain pass: {len(shortlist)}')
    print(f'Additional review required: {len(rows)-len(shortlist)}')
    print(f'Not evaluated: {len(features)-len(rows)}')
    print('Validation errors: 0')
    print('Saved: osm_land_road_terrain_results.geojson')
    print('Saved: osm_land_road_terrain_shortlist.geojson')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=ROOT/'data'/'pilot'/'land_screening')
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args()
    integrate(args.data_dir,args.output_dir or args.data_dir)
