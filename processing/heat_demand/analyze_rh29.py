"""Reproduce RH-29 pilot aggregates; no application or consumer inventory writes."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / 'data/research'
NAMES = {'total': 'heat_tot_curr_density.tif', 'residential': 'heat_res_curr_density.tif', 'non_residential': 'heat_nonres_curr_density.tif'}


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def project(geometry, source, target):
    return transform(Transformer.from_crs(source, target, always_xy=True).transform, geometry)


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(args):
    args.out.mkdir(parents=True, exist_ok=True)
    aoi = unary_union([shape(f['geometry']) for f in json.loads(args.aoi.read_text(encoding='utf-8'))['features']])
    if aoi.is_empty or not aoi.is_valid:
        raise ValueError('Invalid pilot area')
    facilities = read_csv(args.facilities)
    arrays = {}
    signature = None
    for key, name in NAMES.items():
        with rasterio.open(args.rasters / name) as ds:
            current = (ds.crs, ds.transform, ds.shape, ds.nodata)
            if ds.crs.to_epsg() != 3035 or ds.res != (100, 100) or ds.nodata != 0 or ds.count != 1:
                raise ValueError(f'Unexpected raster metadata: {name}')
            if signature is not None and signature != current:
                raise ValueError('Raster grids differ')
            signature = current
            data = ds.read(1).astype(np.float64)
            if not np.isfinite(data).all() or (data < 0).any():
                raise ValueError(f'Unexpected values: {name}')
            arrays[key] = data
    _, affine, dims, _ = signature
    def mask(geom):
        return geometry_mask([project(geom, 4326, 3035)], out_shape=dims, transform=affine, invert=True, all_touched=False)
    pilot_mask = mask(aoi)
    for key, data in arrays.items():
        if ((data > 0) & ~pilot_mask).any():
            raise ValueError(f'Positive exported cells outside RH-39 area: {key}')
    total, res, nonres = (arrays[k] for k in NAMES)
    delta = total - res - nonres
    if not np.allclose(total, res + nonres, rtol=1e-6, atol=1e-6):
        raise ValueError('Sector sum does not reconcile')
    rows = []
    def summarize(scope, scope_id, label, region_mask):
        for key, data in arrays.items():
            values = data[region_mask & (data > 0)]
            rows.append(dict(dataset='Hotmaps',reference_year=2015,scope=scope,scope_id=scope_id,name=label,sector=key,positive_cells=len(values),demand_gwh_year=f'{values.sum()/1000:.9f}',min_mwh_ha_year=f'{values.min():.9f}' if len(values) else '',max_mwh_ha_year=f'{values.max():.9f}' if len(values) else '',mean_mwh_ha_year=f'{values.mean():.9f}' if len(values) else '',source_area_km2='',historical_dh_indicator=''))
    summarize('combined_pilot','pilot','Ploiesti–Brazi',pilot_mask)
    for f in facilities:
        point = Point(float(f['longitude']),float(f['latitude']))
        buffer = project(project(point,4326,32635).buffer(10000, resolution=64),32635,4326)
        summarize('facility_point_10km',f['facility_id'],f['name'],pilot_mask & mask(buffer))
    dh = json.loads(args.district.read_text(encoding='utf-8'))
    ro = [f for f in dh['features'] if f['properties'].get('CNTR_CODE') == 'RO']
    selected = []
    for f in ro:
        geom = shape(f['geometry'])
        if not aoi.intersects(geom):
            continue
        if not geom.is_valid or not aoi.covers(geom):
            raise ValueError('Invalid or partially overlapping DH polygon; do not allocate whole-area demand')
        p = f['properties']
        selected.append(f)
        rows.append(dict(dataset='sEEnergies D5.1 DH',reference_year=2015,scope='district_area',scope_id=p['OBJECTID'],name=p['Placename_assigned'],sector='residential_and_services',positive_cells='',demand_gwh_year=f"{p['HD_345_GJ']/3600:.9f}",min_mwh_ha_year='',max_mwh_ha_year='',mean_mwh_ha_year='',source_area_km2=f"{p['Shape__Area']/1e6:.9f}",historical_dh_indicator=p['Type'] or 'not_marked'))
    write_csv(args.out / 'RH-29-heat-demand-summary.csv',rows)
    subset = {'type':'FeatureCollection','features':selected}
    (args.out / 'RH-29-district-heating-areas.geojson').write_text(json.dumps(subset,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    v = total[pilot_mask & (total>0)]
    edges=[0,25,100,250,500,1000,float('inf')]
    bins=[{'min_inclusive':lo,'max_exclusive':hi if np.isfinite(hi) else None,'cells':int(((v>=lo)&(v<hi)).sum()),'demand_gwh_year':float(v[(v>=lo)&(v<hi)].sum()/1000)} for lo,hi in zip(edges,edges[1:])]
    diagnostics={'positive_cells':len(v),'pilot_center_cells':int(pilot_mask.sum()),'raster_width':dims[1],'raster_height':dims[0],'nodata':0,'total_gwh_year':float(v.sum()/1000),'residential_gwh_year':float(res.sum()/1000),'non_residential_gwh_year':float(nonres.sum()/1000),'signed_sector_residual_mwh':float(delta.sum()),'max_absolute_cell_residual_mwh':float(np.abs(delta).max()),'bins':bins,'share_demand_at_least_100':float(v[v>=100].sum()/v.sum()),'district_input_features':len(dh['features']),'district_input_ro_features':len(ro),'district_input_ro_marked_dh':sum(f['properties']['Type']=='DH' for f in ro),'district_selected':len(selected),'district_demand_gwh_year':sum(f['properties']['HD_345_GJ'] for f in selected)/3600}
    if args.industry:
        industry = read_csv(args.industry)
        local=[r for r in industry if r['Country']=='RO' and r['Longitude'] and r['Latitude'] and aoi.covers(Point(float(r['Longitude']),float(r['Latitude'])))]
        diagnostics['industry_input_rows']=len(industry)
        diagnostics['industry_ro_rows']=sum(r['Country']=='RO' for r in industry)
        diagnostics['industry_pilot_site_ids']=[r['SiteId'] for r in local]
        # Do not republish the extended export until its product-specific terms are reviewed.
    (args.out/'RH-29-validation.json').write_text(json.dumps(diagnostics,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(diagnostics,indent=2))
    return diagnostics


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aoi',type=Path,default=ROOT/'data/pilot/land_screening/combined_search_area.geojson')
    parser.add_argument('--facilities',type=Path,default=ROOT/'data/pilot/facilities.csv')
    parser.add_argument('--rasters',type=Path,default=RESEARCH/'rh29_hotmaps')
    parser.add_argument('--district',type=Path,default=RESEARCH/'RH-29-district-heating-areas.geojson')
    parser.add_argument('--industry',type=Path,help='Optional original local sEEnergies extended CSV')
    parser.add_argument('--out',type=Path,required=True,help='Separate output directory; use a scratch folder for verification')
    run(parser.parse_args())
