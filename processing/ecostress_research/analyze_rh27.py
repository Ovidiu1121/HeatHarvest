"""RH-27 offline feasibility analysis; no Earth Engine calls or production writes."""
import argparse
import datetime as dt
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exports', type=Path, required=True)
    parser.add_argument('--nasa-dir', type=Path, required=True)
    parser.add_argument('--landsat', type=Path, required=True,
                        help='HeatHarvest repository root or archived ZIP')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    inv_path = args.exports / 'RH27_ECOSTRESS_Acquisition_Classified.csv'
    obs_path = args.nasa_dir / 'obst_all_sort.txt'
    qa_path = args.nasa_dir / 'qa_20250423-present.txt'
    inv = pd.read_csv(inv_path)
    assert inv.image_id.is_unique and inv.timestamp_ms.is_unique
    obs, qa = defaultdict(list), defaultdict(list)
    for line in obs_path.read_text().splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(r'ORB=(\d+) SCN=(\d+) t1=(\S+) t2=(\S+) FOV_OBST=(\w+)(?: GeolocationAccuracyQA="([^"]+)")?\s*', line)
        if not m:
            raise ValueError(f'Unrecognized obstruction record: {line}')
        obs[(int(m[1]), int(m[2]))].append(m.groups()[2:])
    for line in qa_path.read_text().splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(r'ECOv002_L1B_GEO_(\d+)_(\d+)_(\d{8}T\d{6})_\d+_\d+\.h5(?: GeolocationAccuracyQA="([^"]+)")?\s*', line)
        if not m:
            raise ValueError(f'Unrecognized geolocation record: {line}')
        qa[(int(m[1]), int(m[2]))].append(m.groups()[2:])
    rows = []
    for r in inv.itertuples():
        orbit, scene = map(int, r.image_id.split('_')[-3:-1])
        t = dt.datetime.fromisoformat(r.datetime_utc)
        key = (orbit, scene)
        o = [x for x in obs[key] if abs((dt.datetime.fromisoformat(x[0])-t).total_seconds()) <= 1]
        q = [x for x in qa[key] if dt.datetime.strptime(x[0], '%Y%m%dT%H%M%S') == t]
        flags = sorted({x[1] for x in q if x[1]} | {x[3] for x in o if x[3]})
        flag = flags[0] if len(flags) == 1 else ('conflict' if flags else 'unknown')
        rows.append(dict(image_id=r.image_id, scene_id=scene,
            obstruction_list_match=any(x[2]=='YES' for x in o),
            geo_qa=flag, geo_source='qa_list' if any(x[1] for x in q) else ('obstruction_list' if any(x[3] for x in o) else 'unavailable'),
            qa_list_match=bool(q), qa_list_match_count=len(q),
            qa_key_timestamp_mismatch=bool(qa[key] and not q),
            obstruction_key_timestamp_mismatch=bool(obs[key] and not o),
            obstruction_timestamps=';'.join(x[0] for x in o),
            qa_timestamps=';'.join(x[0] for x in q)))
    inv = inv.merge(pd.DataFrame(rows), on='image_id', validate='one_to_one')
    inv['quality_status'] = 'scene_metadata_evaluated_pixel_quality_in_facility_inventory'
    files = sorted(args.exports.glob('RH27_quality_plo_*.csv'))
    frames = [pd.read_csv(f) for f in files]
    assert len(frames)==5
    for f in frames:
        assert f.image_id.is_unique and set(f.image_id)==set(inv.image_id)
        assert f.facility_id.nunique()==1
    d = pd.concat(frames, ignore_index=True).merge(inv[['image_id','obstruction_list_match','geo_qa','geo_source','qa_list_match','scene_id','qa_key_timestamp_mismatch','obstruction_key_timestamp_mismatch']], on='image_id', validate='many_to_one')
    assert not d.duplicated(['facility_id','image_id']).any()
    for region in ('aoi','ref'):
        for level in ('relaxed_3k','strict_3k','relaxed_4k'):
            d[f'{region}_{level}_fraction'] = d[f'{region}_{level}']/d[f'{region}_total']
    def passes(level, fraction):
        return (d[f'aoi_{level}_fraction']>=fraction)&(d[f'ref_{level}_fraction']>=fraction)
    d['pass_pixel']=passes('relaxed_3k',.5)
    d['pass_strict_qc']=passes('strict_3k',.5)
    d['pass_80pct']=passes('relaxed_3k',.8)
    d['pass_4k']=passes('relaxed_4k',.5)
    t=pd.to_datetime(d.datetime_utc)
    d['noise_period']=t.between('2025-05-15','2025-07-02',inclusive='left')
    # Acquisition-date sensitivity proxy only: NASA warning concerns production dates.
    d['err_period_acquisition_proxy']=t.between('2025-12-16','2026-06-11',inclusive='left')
    d['bad_geo']=~d.geo_qa.isin(['Best','Good','unknown'])
    d['pass_list']=d.pass_pixel&~d.obstruction_list_match&~d.bad_geo
    d['pass_conservative']=d.pass_list&~d.noise_period&~d.err_period_acquisition_proxy
    d['verified_geo']=d.pass_list&d.geo_qa.isin(['Best','Good'])
    d['verified_geo_conservative']=d.verified_geo&~d.noise_period&~d.err_period_acquisition_proxy
    d['delta_median_c']=d.aoi_lst_c_p50-d.ref_lst_c_p50
    d['aoi_cloud_fraction_known']=d.aoi_cloudy/d.aoi_cloud_known.replace(0,float('nan'))
    d['ref_cloud_fraction_known']=d.ref_cloudy/d.ref_cloud_known.replace(0,float('nan'))
    def status(r):
        if not r.pass_pixel: return 'rejected_pixel_screen'
        if r.obstruction_list_match: return 'excluded_reported_obstruction'
        if r.bad_geo: return 'excluded_unfavorable_geolocation'
        if r.noise_period or r.err_period_acquisition_proxy: return 'excluded_date_sensitivity_screen'
        if r.verified_geo_conservative: return 'provisional_favorable_geolocation'
        return 'provisional_geolocation_unverified'
    d['feasibility_status']=d.apply(status,axis=1)
    cols=['pass_pixel','pass_strict_qc','pass_80pct','pass_4k','pass_list','pass_conservative','verified_geo','verified_geo_conservative']
    summary=[]; pairs=[]
    archive=zipfile.ZipFile(args.landsat) if args.landsat.is_file() else None
    def read_landsat(relative):
        return pd.read_csv(io.BytesIO(archive.read(relative))) if archive else pd.read_csv(args.landsat/relative)
    for fid,g in d.groupby('facility_id'):
        item={'facility_id':fid,'candidate_scenes':len(g),'aoi_pixels':int(g.aoi_total.iloc[0]),'reference_pixels':int(g.ref_total.iloc[0]),'aoi_no_lst_scenes':int((g.aoi_lst_present.fillna(0)==0).sum()),'ref_no_lst_scenes':int((g.ref_lst_present.fillna(0)==0).sum())}
        for c in cols:
            item[c]=int(g[c].sum())
            item[c+'_night']=int((g[c]&(g.solar_class=='night')).sum())
        item['pixel_pass_median_aoi_error_k']=g.loc[g.pass_pixel,'aoi_err_used_k_mean'].median()
        for phase in ('day','night','twilight'):
            item[f'conservative_{phase}_median_delta_c']=g.loc[g.pass_conservative&(g.solar_class==phase),'delta_median_c'].median()
        a=read_landsat(f'data/pilot/landsat/{fid}_anomalies.csv')
        b=read_landsat(f'data/pilot/landsat/{fid}_observations.csv')
        a=a[a.usable].merge(b[['scene_id','scene_center_time_utc']],on='scene_id',validate='one_to_one')
        a['landsat_time']=pd.to_datetime(a.date+' '+a.scene_center_time_utc)
        a['day']=a.landsat_time.dt.date
        g=g[g.pass_pixel].copy();g['day']=pd.to_datetime(g.datetime_utc).dt.date
        m=g.merge(a[['day','landsat_time','scene_id','anomaly_median_c']],on='day',suffixes=('','_landsat'))
        m['time_difference_minutes']=(pd.to_datetime(m.datetime_utc)-m.landsat_time).abs().dt.total_seconds()/60
        m['within_2h']=m.time_difference_minutes<=120
        item['landsat_same_day_pairs']=len(m);item['landsat_same_day_distinct_days']=m.day.nunique()
        item['landsat_2h_pairs']=int(m.within_2h.sum())
        item['landsat_2h_conservative_pairs']=int((m.within_2h&m.pass_conservative).sum())
        item['landsat_2h_favorable_geo_conservative_pairs']=int((m.within_2h&m.verified_geo_conservative).sum())
        summary.append(item)
        pairs.append(m[['facility_id','image_id','datetime_utc','scene_id_landsat','landsat_time','time_difference_minutes','delta_median_c','anomaly_median_c','within_2h','pass_conservative','verified_geo_conservative']])
    if archive: archive.close()
    inv.to_csv(out/'RH-27-acquisition-inventory.csv',index=False)
    d.to_csv(out/'RH-27-observation-inventory.csv',index=False)
    pd.DataFrame(summary).to_csv(out/'RH-27-facility-summary.csv',index=False)
    pd.concat(pairs,ignore_index=True).to_csv(out/'RH-27-landsat-comparison.csv',index=False)
    paths=[inv_path,obs_path,qa_path,*files]
    original=args.exports/'RH27_ECOSTRESS_Acquisition_Inventory.csv'
    if original.exists(): paths.append(original)
    if args.landsat.is_file():paths.append(args.landsat)
    metadata={'input_sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in paths},'scenes':len(inv),'orbits':int(inv.orbit_id.nunique()),'combinations':len(d),'geo_flags':inv.geo_qa.value_counts().to_dict(),'obstruction_matches':int(inv.obstruction_list_match.sum()),'totals':{c:int(d[c].sum()) for c in cols},'night_totals':{c:int((d[c]&(d.solar_class=='night')).sum()) for c in cols}}
    (out/'RH-27-validation.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(json.dumps(metadata,indent=2))

if __name__=='__main__': main()
