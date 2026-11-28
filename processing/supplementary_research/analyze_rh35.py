"""Reproduce RH-35 screening. Run from repository root; research only."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data/research/rh35_supplementary'
BBOX = (25.85, 44.75, 26.23, 45.08)
KEY = ['image_id', 'facility_id']
BANDS = ['temperature_2m','dewpoint_temperature_2m','u_component_of_wind_10m',
         'v_component_of_wind_10m','surface_solar_radiation_downwards_hourly','total_precipitation_hourly']

def read_firms(path):
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith('.csv')]
            if len(names) != 1:
                raise ValueError('Expected one FIRMS CSV in archive')
            with z.open(names[0]) as f:
                return pd.read_csv(f, dtype={'acq_time':str})
    return pd.read_csv(path, dtype={'acq_time':str})

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firms', type=Path, default=OUT/'exports/firms_regional_bbox.csv')
    parser.add_argument('--era', type=Path, default=OUT/'exports/RH35_ERA5Land_ECOSTRESS_Context.csv')
    parser.add_argument('--rh27', type=Path, default=ROOT/'data/research/rh27_ecostress/RH-27-observation-inventory.csv')
    parser.add_argument('--perimeters', type=Path, default=ROOT/'data/pilot/perimeters.geojson')
    parser.add_argument('--area', type=Path, default=ROOT/'data/pilot/land_screening/combined_search_area.geojson')
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args(); out=args.out; out.mkdir(parents=True,exist_ok=True); (out/'exports').mkdir(exist_ok=True)
    raw=read_firms(args.firms)
    if raw.duplicated().any(): raise ValueError('Duplicate FIRMS records')
    west,south,east,north=BBOX
    bbox=raw.loc[raw.longitude.between(west,east)&raw.latitude.between(south,north)].copy()
    bbox.acq_time=bbox.acq_time.str.zfill(4)
    bbox.to_csv(out/'exports/firms_regional_bbox.csv',index=False)
    area=unary_union([shape(f['geometry']) for f in json.loads(args.area.read_text(encoding='utf-8'))['features']])
    assert west<=area.bounds[0] and south<=area.bounds[1] and east>=area.bounds[2] and north>=area.bounds[3]
    project=Transformer.from_crs(4326,32635,always_xy=True).transform
    perimeters={f['properties']['facility_id']:transform(project,shape(f['geometry'])) for f in json.loads(args.perimeters.read_text(encoding='utf-8'))['features']}
    assert len(perimeters)==5 and all(p.is_valid for p in perimeters.values())
    points=[Point(x,y) for x,y in zip(bbox.longitude,bbox.latitude)]
    pilot=bbox.loc[[area.covers(p) for p in points]].copy()
    projected=[transform(project,Point(x,y)) for x,y in zip(pilot.longitude,pilot.latitude)]
    summaries=[]
    for fid,poly in sorted(perimeters.items()):
        ds=np.array([poly.distance(p) for p in projected]); pilot[f'{fid}_distance_m']=ds
        summaries.append({'facility_id':fid, 'inside_or_boundary':int((ds==0).sum()), **{f'within_{r}m':int((ds<=r).sum()) for r in (250,500,1000)}, 'distinct_days_within_500m':int(pilot.loc[ds<=500,'acq_date'].nunique())})
    cols=[f'{fid}_distance_m' for fid in sorted(perimeters)]
    pilot['nearest_facility_id']=pilot[cols].idxmin(axis=1).str.replace('_distance_m','',regex=False)
    pilot['nearest_perimeter_distance_m']=pilot[cols].min(axis=1)
    pilot['screening_status']=np.where(pilot.nearest_perimeter_distance_m<=500,'near_industrial_perimeter_unconfirmed','outside_500m_screening_threshold')
    pilot.to_csv(out/'RH-35-firms-pilot-detections.csv',index=False)
    pd.DataFrame(summaries).to_csv(out/'RH-35-firms-facility-summary.csv',index=False)
    met=pd.read_csv(args.era); obs=pd.read_csv(args.rh27)
    assert not met.duplicated(KEY).any() and not obs.duplicated(KEY).any()
    assert set(map(tuple,met[KEY].to_numpy()))==set(map(tuple,obs[KEY].to_numpy()))
    m=met.merge(obs[KEY+['timestamp_ms','solar_class','pass_conservative','verified_geo_conservative','delta_median_c']],on=KEY,validate='one_to_one',suffixes=('','_rh27'))
    assert (m.timestamp_ms==m.timestamp_ms_rh27).all() and (m.solar_class==m.solar_class_rh27).all()
    m=m.drop(columns=['timestamp_ms_rh27','solar_class_rh27'])
    m['meteo_complete']=m[BANDS].notna().all(axis=1)
    m['air_temperature_c']=m.temperature_2m-273.15
    m['dewpoint_temperature_c']=m.dewpoint_temperature_2m-273.15
    m['solar_radiation_w_m2_raw']=m.surface_solar_radiation_downwards_hourly/3600
    m['precipitation_mm_raw']=m.total_precipitation_hourly*1000
    m['wind_speed_m_s']=np.hypot(m.u_component_of_wind_10m,m.v_component_of_wind_10m)
    m['negative_solar_flag']=m.solar_radiation_w_m2_raw<0
    m['negative_precipitation_flag']=m.precipitation_mm_raw<0
    # No imputation and no physical interpretation of negative accumulated amounts.
    m.to_csv(out/'RH-35-era5-context-matched.csv',index=False)
    agg=[]
    for (fid,solar),g in m.groupby(['facility_id','solar_class']):
        h=g[g.pass_conservative & g.meteo_complete]
        agg.append({'facility_id':fid,'solar_class':solar,'candidate_rows':len(g),'complete_rows':int(g.meteo_complete.sum()),'conservative_complete_rows':len(h),'conservative_median_air_c':h.air_temperature_c.median(),'conservative_median_solar_w_m2_raw':h.solar_radiation_w_m2_raw.median(),'conservative_median_delta_lst_c':h.delta_median_c.median()})
    pd.DataFrame(agg).to_csv(out/'RH-35-era5-facility-summary.csv',index=False)
    stats={ 'firms_input_rows':len(raw),'firms_bbox_rows':len(bbox),'firms_pilot_rows':len(pilot),'firms_pilot_distinct_days':int(pilot.acq_date.nunique()), 'firms_pilot_by_year':pilot.acq_date.str[:4].value_counts().sort_index().to_dict(), 'firms_pilot_by_daynight':pilot.daynight.value_counts().to_dict(),'firms_pilot_by_type':{str(k):int(v) for k,v in pilot.type.value_counts().items()},'firms_within_500m_unique':int((pilot.nearest_perimeter_distance_m<=500).sum()),'firms_inside_unique':int((pilot.nearest_perimeter_distance_m==0).sum()), 'pilot_area_km2':transform(project,area).area/1e6, 'era_rows':len(m), 'era_unique_acquisitions':int(m.image_id.nunique()),'era_complete_rows':int(m.meteo_complete.sum()),'era_missing_acquisitions':m.loc[~m.meteo_complete,'image_id'].unique().tolist(),'era_distinct_cells':len(m[['grid_x','grid_y']].drop_duplicates()),'era_max_instant_offset_minutes':float(m.instant_offset_min.abs().max()),'conservative_complete_rows':int((m.pass_conservative&m.meteo_complete).sum()),'verified_geo_conservative_complete_rows':int((m.verified_geo_conservative&m.meteo_complete).sum()),'negative_solar_rows':int(m.negative_solar_flag.sum()),'negative_precipitation_rows':int(m.negative_precipitation_flag.sum()),'era_summary_by_solar':m.groupby('solar_class')[['air_temperature_c','solar_radiation_w_m2_raw','wind_speed_m_s']].median().to_dict(orient='index'), 'source_sha256':{k:sha(getattr(args,k)) for k in ('firms','era','rh27','perimeters','area')}}
    (out/'RH-35-validation.json').write_text(json.dumps(stats,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(stats,indent=2))

if __name__=='__main__': main()
