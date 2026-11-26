# RH-29 — Heat demand data feasibility assessment

**Research date:** 26 November 2026 | **Region:** Ploiești–Brazi, Romania

**Recommendation:** GO for contextual evidence; NO-GO for verified individual demand or automated consumer ranking. Team approval remains to be recorded.

## 1. Scope and source assessment

The study uses the existing RH-39 combined search area (five 10 km point buffers, UTM 35N, reported area 590.21 km²) and facility catalog from the archived HeatHarvest project. This is a geographic research boundary, not a feasible pipeline service area. The companion dataset inventory records access, license, year, resolution, limitations and test status.

### Hotmaps building heat density — tested

The three layers describe modeled final energy demand for building space heating and domestic hot water, 2015 reference year, nominal 100 m × 100 m grid, EPSG:3035, MWh/ha/year. Non-residential demand is not industrial process or greenhouse heating. The source repositories document version 0.18.0 and CC BY 4.0 [1–4]. The supplied GeoTIFFs are selected-area exports from Citiwatts; the platform information link identifies the original Hotmaps total layer. The exact continental source checksum was not independently compared. Spatial disaggregation is not individual metering; grid resolution does not imply local measurement accuracy.

### PETA 5.2 — documentary assessment

The atlas offers historical and prospective heat-demand and district-heating context [5]. The nominal demand grid is 100 m, but the atlas warns that confidence in actual demand at that scale is limited. Public visualization does not imply reuse permission for every layer. No separate PETA 5.2 raster was acquired or tested; the related D5.1 polygons below use earlier PETA/HRE demand evidence, not independent validation of PETA 5.2.

### sEEnergies D5.1 district heating areas — tested

Variable-size polygons, geographic coordinates CRS84. D5.1 aggregates residential/service heat demand for density classes 3–5, based on 2015 demand evidence and historical district heating system data [6–8]. `Type = DH` marks a historically identified actual district-heating area; null means not marked in that source, not verified absence today. Demand is not measured delivered district heat, network capacity, pipe routing or customer loads. Report p. 14 confirms CC BY 4.0 for the district and core industrial datasets [6].

### Industrial excess heat — sEEnergies tested; Hotmaps prior RH-38 review

Hotmaps Industrial Database version 0.2.0 is CC BY 4.0 and refers to 2014 [9]. The prior RH-38 review identified Petrobrazi (1503), Petrotel (850) and Vega (4752), with missing production/fuel values and zero excess-heat fields. These fields are inconclusive, not proof of zero potential. No fresh industrial Hotmaps export is bundled. See RH-38 report for the original analysis.

The supplied D5.1 Industry With Demand Data CSV contains 1,842 records, 42 Romanian records and three points within the RH-39 boundary: Petrotel (850), Petrobrazi (1503), Vega (4752). These match existing pilot sources, not newly identified consumers. The two Brazi plants have no distinct match in this export. Historical model estimates (principally 2015) of excess heat, fuel and electricity demand in TJ/year cannot be treated as current recoverable power or verified addressable consumer demand [6,10]. Core D5.1 license is documented; exact extended export and extra demand fields require product-specific review. The full CSV and its extended values are not bundled; retain locally for optional reproduction.

### Agricultural opportunities — documentary assessment

Eurostat agricultural census IFSGRID (2020) supplies aggregate farm statistics using variable-resolution grids, minimum cell size 1 km² [11]. It provides regional context, not named heated greenhouses. Local coverage and product-specific reuse conditions remain untested. OSM `building=greenhouse` and `landuse=greenhouse_horticulture` may identify candidate locations [12], subject to ODbL attribution and applicable share-alike obligations. Verify identities, commercial activity, heated area, actual heating requirements and seasonality independently. RH-39 development sites are preliminary land candidates, not existing farms or legally available land. No new agricultural inventory was generated.

## 2. Reproducible tests

The script `processing/heat_demand/analyze_rh29.py` verifies aligned rasters (CRS, affine, shape, one band, 100 m resolution, NoData=0), finite nonnegative values and sector consistency. The pilot polygon is projected from WGS84 to EPSG:3035. A pixel-center mask (`all_touched=False`) is used without fractional allocation or resampling. All positive export pixels lie within the pilot. Each cell is one hectare, so sum of MWh/ha values yields annual MWh, divided by 1,000 for GWh. Facility-specific areas use reconstructed 10 km UTM 35N point buffers (64 segments per quadrant), intersected with the pilot mask. They overlap and must not be added; they are distinct from RH-39 perimeter distances.

For district areas, Romanian features are intersected with the pilot polygon. All five matches are valid and fully contained, so published demand can be used without prorating. The script refuses partial matches instead of inventing allocations. GJ/year divided by 3,600 yields GWh/year. Original properties and geometry are preserved. The optional industrial check tests whether Romanian site points are covered by the pilot.

### 2.1 Hotmaps pilot results

| Metric | Result |
|---|---:|
| Raster width × height | 249 × 304 |
| Bounding rectangle cells | 75,696 |
| Pixel centers in pilot mask | 59,053 |
| Positive cells in each layer | 12,009 |
| Total modeled demand (GWh/year) | 1,094.970032 |
| Residential (GWh/year) | 954.277358 |
| Non-residential (GWh/year) | 140.692674 |
| Mean positive total cell (MWh/ha/year) | 91.179118 |
| Min/max positive total cell (MWh/ha/year) | 0.229145 / 1,367.296509 |

Residential share is 87.15%, non-residential share 12.85%. Positive cells cover 120.09 km² of grid area; zero is the NoData sentinel and cannot be distinguished from true zero demand. The mean is for positive cells, not the entire pilot. Citiwatts reports 589.3 km² (RH-39 590.21 km²), 1,093.86 GWh/year, 11,988 counted cells and 91.25 MWh/ha/year average. Raster sum exceeds the portal total by 1.110032 GWh/year (0.1015%), with 21 additional positive cells. Exact cause unresolved; boundary/aggregation differences are a hypothesis. Preserve both results. Signed total-minus-sector residual = 0.000411678 MWh (0.412 kWh); maximum absolute cell residual = 0.000061035 MWh. This is float32 consistency, not validation of the modeled demand.

| Positive density (MWh/ha/year) | Cells |
|---|---:|
| >0 to <25 | 5,261 |
| 25 to <100 | 3,710 |
| 100 to <250 | 1,859 |
| 250 to <500 | 750 |
| 500 to <1,000 | 401 |
| ≥1,000 | 28 |

The 3,038 cells at or above 100 MWh/ha/year account for 76.879% of total modeled demand. Bins are descriptive, not economic feasibility thresholds.

### 2.2 Facility context (GWh/year, modeled 2015)

| Facility | Residential | Non-residential | Total |
|---|---:|---:|---:|
| Petrobrazi | 791.35 | 106.29 | 897.64 |
| Petrom Brazi CCPP | 789.89 | 111.84 | 901.73 |
| CET Brazi | 794.63 | 113.47 | 908.10 |
| Petrotel | 821.30 | 107.94 | 929.24 |
| Vega | 844.75 | 123.11 | 967.86 |

Overlapping geographic totals are not verified demand addressable by each facility. Do not sum them or rank plants by these numbers. Timing, temperature, network access and available heat remain unknown.

### 2.3 District heating areas

Original export: 47,297 features, 351 Romanian features, 62 Romanian features marked DH. Five fully inside pilot.

| Area | Source area (km²) | Demand (GWh/year) | Historical DH flag |
|---|---:|---:|---|
| Ploiești | 19.355 | 515.77 | DH |
| Negoiești | 1.315 | 14.97 | Not marked |
| Arva | 0.225 | 3.12 | Not marked |
| Boldești-Scăeni | 0.220 | 2.07 | Not marked |
| Țânțăreni | 0.120 | 1.67 | Not marked |
| Total | 21.235 | 537.60 | — |

Ploiești represents approximately 95.94% of the total in these five polygons. Hotmaps covers a broader demand distribution while D5.1 aggregates selected concentrated areas. Do not add the two datasets' totals or treat them as independent measurements.

## 3. Reuse and integration decision

- GO: use Hotmaps total/residential/non-residential and D5.1 district polygons as optional contextual layers, displaying modeled status, year, units, source, license and missing-data limitations.
- Conditional GO: historical industrial excess-heat evidence, distinct from operator measurements and Landsat surface temperature. Review extended export permissions before release.
- NO-GO: create new RH-11 consumers from demand cells/polygons, assign verified business loads, modify ranking or infer demand for RH-39 development sites.
- NO-GO: automatic adaptive radius or project feasibility claims. Retain RH-38 decision; actual source/sink loads, temperature, temporal compatibility, routes, network capacity and costs require validation.

CC BY 4.0 permissions are documented for Hotmaps and core D5.1 district data [1–3,6]. Retain attribution, license links and changes when redistributing. No third-party basemap imagery is bundled. PETA layer rights, agricultural product exceptions and exact industrial extended export terms remain unresolved. This is a dataset assessment, not legal advice.

Under RH-31, define separate modeled demand, district area and industrial evidence types with source ID, year, geometry/CRS, method, unit, license, coverage, NoData and uncertainty. Under RH-34 consider optional demand overlays, independent of RH-40 opportunity display modes and RH-50 satellite thermal layers. Team approval required. No runtime application changes are included.

## 4. Acceptance criteria and deliverables

| Criterion | Evidence |
|---|---|
| Sources, access and licenses | Inventory, attribution, references; open license questions flagged |
| Geographic coverage | Actual spatial tests of Hotmaps and D5.1 |
| At least one dataset tested | Three rasters, district polygons and industrial points |
| Data quality and possible uses | Sections 1–3 and validation outputs |
| RH-11 or context decision | Context only recommended; team approval to record |

The package contains three original pilot raster exports, portal indicator CSV, 23-row summary, five district polygons, validation JSON, source inventory, attribution and reproducible Python script. Full European source exports stay local. Full-input analysis and rerun with the five-feature subset produce the same summary and subset. No backend, frontend, consumer inventory, ranking or radius changes are needed.

## References

1. Hotmaps, Andreas Müller and Mostafa Fallahnejad, total heat density: https://doi.org/10.5281/zenodo.4687129 ; https://gitlab.com/hotmaps/buildings/heat/heat_tot_curr_density/-/raw/master/datapackage.json
2. Hotmaps residential: https://doi.org/10.5281/zenodo.4687120 ; https://gitlab.com/hotmaps/buildings/heat/heat_res_curr_density/-/raw/master/datapackage.json
3. Hotmaps non-residential: https://doi.org/10.5281/zenodo.4687113 ; https://gitlab.com/hotmaps/buildings/heat/heat_nonres_curr_density/-/raw/master/datapackage.json
4. Open Source Data for Gross Floor Area and Heat Demand Density on the Hectare Level for EU 28, Energies 2019, 12, 4789: https://doi.org/10.3390/en12244789 ; portal https://citiwatts.eu/map
5. PETA 5.2: https://www.arcgis.com/apps/webappviewer/index.html?id=8d51f3708ea54fb9b732ba0c94409133
6. sEEnergies D5.1 Excess heat potentials of industrial sites in Europe (2020), pp. 14–15: https://publica-rest.fraunhofer.de/server/api/core/bitstreams/6bf230c1-abcf-4fa8-b199-24ae88191594/content ; revised report https://zenodo.org/records/4785411
7. sEEnergies licensing statement: https://www.seenergies.eu/2020/06/03/excess-heat-potentials-of-industrial-sites-in-europe/
8. D5.1 district export: https://s-eenergies-open-data-euf.hub.arcgis.com/datasets/b62b8ad79f0e4ae38f032ad6aadb91a0_0
9. Hotmaps industrial: https://doi.org/10.5281/zenodo.4687147 ; https://gitlab.com/hotmaps/industrial_sites/industrial_sites_Industrial_Database/-/raw/master/datapackage.json
10. Extended D5.1 industry export: https://s-eenergies-open-data-euf.hub.arcgis.com/datasets/5e36c0af918040ed936b4e4c101f611d_0/about ; methodology https://doi.org/10.3390/su13031439
11. Eurostat IFSGRID https://doi.org/10.5281/zenodo.14852709 ; reuse https://ec.europa.eu/eurostat/help/copyright-notice
12. OSM greenhouse tagging https://wiki.openstreetmap.org/wiki/Tag:building%3Dgreenhouse ; license https://www.openstreetmap.org/copyright
13. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
