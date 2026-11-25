# RH-26 — Public data source inventory and licensing

Review date: 2026-11-25 (initial inventory 2026-11-24). Scope: HeatHarvest MVP, Ploiești–Brazi, Romania (plo_001–plo_005). Status: source-selection inventory updated after review of original ROSPIN terms; team approval pending. This is a documentation audit, not a completed coverage test or a legal opinion. No new dataset has been downloaded or integrated during this review.

## 1. Decision summary

| Source | Recommendation | Timing | Related task |
|---|---|---|---|
| USGS Landsat 8/9 C2 L2 | Integrate (retain existing pipeline) | MVP | RH-10, RH-41, RH-49 |
| OpenStreetMap | Integrate (retain and extend) | MVP | RH-11, RH-39 |
| ESA WorldCover 2021 v200 | Integrate (retain and extend) | MVP | RH-33, RH-39 |
| Copernicus Sentinel-2 L2A | Integrate for visual validation | MVP | RH-33, RH-39 |
| EEA Industrial Emissions Portal | Investigate Further; prioritize record matching | MVP | RH-28 |
| NASA ECOSTRESS | Investigate Further; conditional integration | MVP if RH-27 passes | RH-27, RH-30 |
| Hotmaps | Investigate Further | MVP contextual evidence if validated | RH-29 |
| PETA 5.2 | Investigate Further | Optional/future | RH-29 |
| NASA FIRMS/VIIRS | Investigate Further | Optional/future | RH-35 |
| ERA5-Land | Investigate Further | Optional/future | RH-35 |
| CORINE Land Cover | Investigate Further | Optional contextual layer | RH-39 |
| Sentinel-3 SLSTR L2 | Not Suitable for individual facility screening | Future regional context only | RH-35 |
| EMB3Rs | Not Suitable as an unverified source of facility data | Methodology/competition research | RH-23, RH-38 |
| Bytes2Heat | Not Suitable as an unverified source of facility data | Competition research | RH-23 |
| HeatMineDH Explorer | Not Suitable as an unverified source of facility data | Methodology/competition research | RH-23, RH-29 |
| AIM Space educational package | Not Suitable for commercial/public redistribution | Restricted educational use only | RH-22, RH-24, RH-48 |

“Integrate” means selected for use or continued use, subject to product-specific validation and attribution. “Investigate Further” requires a downstream feasibility decision. “Not Suitable” is specific to the stated use, not a judgment of the source's overall quality.

## 2. Earth observation datasets

### 2.1 Landsat 8/9 — USGS Collection 2 Level 2

- Official product: https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products
- Access: https://www.usgs.gov/landsat-missions/landsat-data-access ; existing GEE collections `LANDSAT/LC08/C02/T1_L2`, `LANDSAT/LC09/C02/T1_L2`.
- Coverage: global; Landsat 8 since 2013 and Landsat 9 since 2021; usable L2 ST observations depend on acquisition and quality. Each satellite repeats approximately every 16 days.
- Attributes: ST_B10 (scaled Kelvin), QA_PIXEL, ST_QA (temperature uncertainty), scene ID and acquisition time. Native thermal sampling approximately 100 m; delivered on a 30 m grid. Resampling does not increase independent thermal resolution.
- Licensing: independently obtained USGS Landsat data are public domain. Credit USGS and preserve scene/product identifiers. GEE service terms are separate from data rights.
- Access/cost: USGS download; GEE requires a registered project and appropriate permissions. Noncommercial GEE is subject to eligibility and quotas; commercial use is paid.
- Limitations: cloud, emissivity, solar heating, overpass time, mixed pixels, reference area contamination. No direct recoverable-heat measurement.
- Existing implementation: `processing/satellite/README.md` describes QA masks, reference-area construction and p99 anomaly methodology. Continue RH-41; RH-49 requires separately prepared georeferenced raster layers, not fabricated hotspots.
- Decision: Integrate (MVP).
- Service terms: https://developers.google.com/earth-engine/guides/access ; https://developers.google.com/earth-engine/guides/transition_to_commercial

### 2.2 ECOSTRESS — NASA LP DAAC

- Access: https://search.earthdata.nasa.gov/search?q=ECOSTRESS+V002 ; https://cmr.earthdata.nasa.gov/search/site/collections/directory/LPCLOUD/gov.nasa.eosdis
- Candidate products: ECO_L2G_LSTE and ECO_L2G_CLOUD, version 002; evaluate newer version 003 separately before selecting a version, without mixing versions silently.
- Coverage: ISS orbital coverage includes Romania in principle; observations since 2018, irregular local acquisition times. Actual pilot coverage and usable daytime/nighttime counts are untested.
- Resolution/attributes: nominal 70 m; land surface temperature (K), emissivity, quality flags, time, geolocation and cloud information. Read version-specific metadata for scale and fill values.
- Access/cost: free Earthdata Login; search and download via NASA Earthdata/CMR; storage and processing costs are separate.
- Licensing: NASA Earthdata explicitly lists ECO_L2G_LSTE v003 as openly shared without restriction. NASA-led mission data default to CC0 unless otherwise marked. Cite the exact product/version, do not imply NASA endorsement, and check the selected cloud-mask product metadata as well. https://doi.org/10.5067/ECOSTRESS/ECO_L2G_LSTE.003 ; https://doi.org/10.5067/DOC/ESCO/ESDS-RFC-055
- Limitations: irregular revisit, clouds, geolocation, different observation times and retrieval methodology. Independent evidence should not be averaged with Landsat without justification.
- Version 003 product identifiers: https://doi.org/10.5067/ECOSTRESS/ECO_L2G_LSTE.003 ; https://doi.org/10.5067/ECOSTRESS/ECO_L2G_CLOUD.003 ; tiled GeoTIFF option https://doi.org/10.5067/ECOSTRESS/ECO_L2T_LSTE.003. Evaluate both versions in RH-27; no coverage decision has been made.
- Version 003 announcement: https://forum.earthdata.nasa.gov/viewtopic.php?t=7884
- Decision: Investigate Further (RH-27); RH-30 only after a documented Go decision.

### 2.3 FIRMS / VIIRS active fire and thermal anomalies — NASA/NOAA

- Access: https://firms.modaps.eosdis.nasa.gov/content/active_fire/ ; archive https://firms.modaps.eosdis.nasa.gov/download/ ; API/web services (MAP_KEY where required).
- Product metadata: https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html
- Coverage: global, day/night overpasses; S-NPP archive from 2012, additional NOAA satellites in later years. Exact historical date ranges depend on selected product.
- Resolution/attributes: nominal 375 m fire detection, coordinates, acquisition time, confidence, brightness temperature (K), FRP (MW), day/night. Type classification is available only in applicable standard-quality records.
- Access/cost: free data access, request/account or MAP_KEY depending on access method. Prefer standard-quality archived data for retrospective analysis.
- Licensing: follow NASA/FIRMS citation, acknowledgement and disclaimer requirements; when redistributing, retain or link the applicable disclaimer. https://developers.google.com/earth-engine/datasets/catalog/NASA_LANCE_SNPP_VIIRS_C2
- Limitations: detects intense thermal events, including flares and unrelated fires; non-detection does not prove no industrial heat. FRP is radiative power, not recoverable thermal power. Nearby plants may share pixels.
- Decision: Investigate Further (RH-35); optional supporting evidence, not a replacement for Landsat.

### 2.4 Sentinel-2 L2A — Copernicus

- Access: https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2 ; Copernicus Browser/download/API; GEE harmonized surface reflectance collection is an alternative.
- Coverage: global land coverage, mission since 2015; L2A archive availability depends on date/location. Nominal combined revisit around five days with two operational satellites.
- Resolution/attributes: optical bands at 10, 20 and 60 m; reflectance, scene classification and acquisition metadata. No thermal infrared LST measurement.
- Licensing: free, full and open Sentinel data; follow Sentinel legal notice, including credit for original or modified data. https://dataspace.copernicus.eu/terms-and-conditions
- Access/cost: registration may be required; free access subject to service quotas.
- Use: check facility perimeters, roads, land cover, apparent undeveloped areas and rooftop/PV changes. Compare cloud-free images with WorldCover and OSM.
- Limitations: clouds, shadows, seasonal agriculture; visual inspection cannot prove ownership, zoning or current availability.
- Decision: Integrate for RH-33 and RH-39 validation (MVP), without claiming completed pilot inspection.

### 2.5 Sentinel-3 SLSTR Level 2 LST

- Access: https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-3 ; https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S3SLSTRL2.html
- Coverage: global, Sentinel-3 mission since 2016; daytime/nighttime observations. LST resolution approximately 1 km; temperature in K with quality/uncertainty metadata.
- Access/cost/licensing: free open Sentinel data, registration and service quotas as applicable; use Copernicus attribution and legal notice (section 2.4).
- Limitations: mixed pixels at pilot scale, particularly within the closely spaced Brazi cluster.
- Decision: Not Suitable for individual facility screening; regional context only in a future version.

## 3. Industrial and heat-demand data

### 3.1 EEA European Industrial Emissions Portal

- Access: https://industry.eea.europa.eu/industrial-emissions/dataset ; https://www.eea.europa.eu/en/datahub/datahubitem-view/9405f714-8015-4b5b-a63c-280b82861b3d/download
- Coverage: European industrial reporting, including Romania; annual reporting, with years and completeness dependent on table/reporting obligations.
- Attributes: facility identifiers, operator/name, coordinates, industrial activity, pollutants and releases, large combustion plant energy input and emissions where reported. Preserve original units (e.g. energy and mass units as specified in the data dictionary) and reporting year; do not assume a universal energy unit.
- Access/cost: public portal and downloadable datasets, no paid subscription identified for these downloads.
- Licensing: Official February 2026 v16 tabular and spatial metadata specify CC BY 4.0, copyright holder EEA. Commercial and noncommercial reuse is allowed under that licence, with attribution and indication of modifications. Record the exact release used, including any newer version or exceptions. Tabular: https://doi.org/10.2909/657ac3cb-affa-4295-a4a9-27b4f539adab ; spatial: https://doi.org/10.2909/3bbf28cb-70e8-4073-8fe9-8c1d9c513f52
- Limitations: reporting thresholds, annual lag, differing facility/installation identifiers; missing data are not zero. Fuel input, emissions or electricity output cannot be converted to recoverable heat without justified process-level data.
- Decision: Investigate Further (high priority RH-28). Search all five facilities; publish only validated matches. No match has been asserted here.

### 3.2 Hotmaps — heat demand density and excess-heat datasets

- Access: https://wiki.hotmaps.eu/en/Hotmaps-open-data-repositories ; https://gitlab.com/hotmaps/buildings/heat/heat_tot_curr_density
- Coverage: original EU-28 model datasets, including Romania. Historical/model reference years vary by dataset; record the exact revision, year and units on download.
- Attributes: modeled building heat-demand density (hectare/100 m grid for the relevant product), industrial benchmark/excess heat information, where available. Preserve raster units (commonly MWh/ha/year for annual heat density; confirm metadata).
- Access/cost: open downloadable repositories, no paid access identified; local raster processing needed.
- Licensing: the specific total heat-demand density repository explicitly specifies CC BY 4.0 (https://gitlab.com/hotmaps/buildings/heat/heat_tot_curr_density). Commercial reuse and redistribution are permitted with attribution and indication of changes. Verify other repositories individually; do not generalize this licence to every Hotmaps layer.
- Limitations: modeled aggregate demand, not verified demand or a list of individual customers. A 100 m output grid does not imply measured demand at 100 m accuracy.
- Decision: Investigate Further (RH-29); use as contextual evidence only if a Romanian raster extract and its metadata are validated.

### 3.3 PETA — Pan-European Thermal Atlas 5.2

- Access: https://www.arcgis.com/apps/webappviewer/index.html?id=8d51f3708ea54fb9b732ba0c94409133 ; viewer directs users to the sEEnergies Open Data Hub for full downloads: https://s-eenergies-open-data-euf.hub.arcgis.com/. Example district heating dataset: https://s-eenergies-open-data-euf.hub.arcgis.com/datasets/b62b8ad79f0e4ae38f032ad6aadb91a0_0 . Background: https://heatroadmap.eu/maps/
- Coverage: European heat planning; verify exact Romania coverage, model vintage and layer availability when downloading.
- Attributes: modeled heat/cold demand density and planning layers; some layers use a 100 m grid. The viewer itself warns against interpreting this as confidence in individual 100 m demand values. Confirm original units and year per layer.
- Access/cost: public viewer; download route indicated, but actual download and dataset license not tested.
- Licensing: redistribution rights for the intended heat-demand layer remain unconfirmed after checking the viewer and hub discovery pages. Public access alone is not a licence. Do not integrate or republish this layer until the exact item licence is verified; prefer the confirmed Hotmaps product for the MVP.
- Limitations: aggregated/modelled demand and planning assumptions; not individual verified consumers.
- Decision: Investigate Further (RH-29), lower priority than Hotmaps.

## 4. Land use and development-site screening

### 4.1 OpenStreetMap (OSM)

- Access: https://www.openstreetmap.org/ ; Overpass API https://overpass-api.de/ or appropriate regional extracts. Existing repo has OSM perimeter and consumer workflows.
- Coverage: global, continuously updated, including Romania. Vector geometry has no fixed resolution or uniform completeness.
- Attributes: nodes/ways/relations, landuse, buildings, roads, industrial polygons, agricultural/greenhouse tags, IDs; retain original tags and retrieval date.
- Access/cost: open data; public API/tiles have usage limits and separate service policies. Cache reproducible extracts; choose compliant hosting/tile usage.
- Licensing: ODbL 1.0; attribution `© OpenStreetMap contributors` with https://www.openstreetmap.org/copyright. Public use of derivative databases may trigger share-alike and access obligations; distinguish derivative databases, collective databases and produced works. Do not assume all combined data must use one license.
- Limitations: variable completeness and freshness, missing buildings/roads, no ownership or zoning verification. Absence of a building tag does not prove vacant land.
- Decision: Integrate (MVP). Maintain OSM provenance and review ODbL implications for candidate GeoJSON before public hosting.

### 4.2 ESA WorldCover 2021 v200

- Access: https://esa-worldcover.org/en/data-access ; https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200
- Coverage: global, 2021 classification (v200); 2020 v100 is a separate historical product.
- Resolution/attributes: 10 m raster, land-cover class (categorical codes, e.g. cropland 40, built-up 50); derived from Sentinel-1 and Sentinel-2.
- Access/cost: free download via public cloud/Zenodo or GEE; GEE conditions separate.
- Licensing: CC BY 4.0. Follow recommended ESA WorldCover attribution, including modified Copernicus Sentinel data and consortium credit. https://github.com/ESA-WorldCover/esa-worldcover-datasets
- Limitations: classification errors and age of product; cropland is not unused land; built-up mask is not cadastral evidence.
- Decision: Integrate (MVP). Already used in existing Landsat reference methodology; use as one screening input for RH-39, then check recent Sentinel-2 and OSM data.

### 4.3 CORINE Land Cover 2018 — Copernicus Land Monitoring Service

- Access: https://land.copernicus.eu/en/products/corine-land-cover
- Coverage: European land-cover inventories at multi-year intervals, including Romania. Candidate product CLC 2018.
- Resolution/attributes: 100 m raster or vector; categorical land use/cover; minimum mapping unit 25 ha, minimum linear width 100 m.
- Access/cost: open product download; registration/service conditions may apply.
- Licensing: Copernicus Land Monitoring Service data policy and attribution: https://land.copernicus.eu/en/data-policy ; https://land.copernicus.eu/en/faq/data-use-terms-and-conditions/how-do-i-cite-clms-data
- Limitations: too generalized and old for identifying small current candidate sites. Not cadastral land availability.
- Decision: Investigate Further as broad context; WorldCover + OSM + Sentinel-2 are preferred for MVP.

## 5. Meteorological context

### 5.1 ERA5-Land — Copernicus Climate Data Store / ECMWF

- Access: https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land?tab=overview ; CDS API after registration and acceptance of terms.
- Coverage: global land reanalysis, hourly, 1950 to present with publication lag.
- Resolution/attributes: native approximately 9 km; distributed 0.1° grid. 2 m air temperature (K), surface solar radiation downwards (J/m² with accumulation conventions), wind and other variables. Use UTC/time-matching and correct units.
- Access/cost: free data access subject to account, terms, request limits and processing costs.
- Licensing: official CDS STAC metadata for the hourly ERA5-Land collection specify CC BY 4.0: https://cds.climate.copernicus.eu/stac-browser/collections/reanalysis-era5-land . Commercial reuse and redistribution are permitted subject to attribution, licence notice and indication of changes. Preserve the CDS dataset citation and applicable Copernicus acknowledgement.
- Limitations: modeled regional meteorology, not facility-level measured air temperature or industrial heat; coarse grid.
- Decision: Investigate Further (RH-35); optional context for interpreting Landsat observations, not mandatory for MVP.

## 6. Existing waste-heat platforms

| Platform | Public resource and coverage | Potential use | Access/rights and decision |
|---|---|---|---|
| EMB3Rs | https://www.emb3rs.eu/platform/ ; https://github.com/Emb3rs-Project ; European project, modelling modules and case studies | Methodology for heat matching and technical/economic modelling; RH-38 and RH-23 | Open-source modules are available; inspect each code/data license separately. No reusable Romanian facility database, uniform resolution or reporting period confirmed. Not Suitable as an unverified data feed. |
| Bytes2Heat | https://www.bytes2heat.de/tools ; https://bytes2heat.de/tools/matching-tool ; data-centre waste heat matching | Competitor UX/business comparison | Public tool does not establish open database/API rights. No pilot coverage, dataset units, resolution, temporal coverage or redistribution license confirmed. Not Suitable as an unverified data feed. |
| HeatMineDH Explorer | https://cities.ait.ac.at/projects/heatminedh/help/WelcometotheHeatMineDHExplorer.html | Context on GIS-based low-grade heat estimates and district heating | Public viewer uses GIS/open-source inputs and literature; this does not establish rights to its resulting database. Pilot coverage, downloadable dataset terms, units and resolution not confirmed. Not Suitable as an unverified data feed. |

Do not scrape these platforms or copy their records into the application unless the underlying dataset and its redistribution rights are explicitly established. Public methodology and published research can be cited without copying restricted data.

## 7. ROSPIN educational data and commercial use

Reviewed primary documents supplied by the team on 2026-11-25: `00_TERMS_OF_USE_READ_FIRST.txt` (sections 1–8) and `01_DATA_GUIDE.pdf`, version 1.0, 22 October 2026 (sections 1.1–1.6, 2, 6, 12 and 13). These are internal references; this inventory does not require redistributing the original package.

- Scope: the AIM Space package is for accepted Masterclass participants, mentors and trainers only, under temporary, personal, non-transferable permission. The stricter of the package terms and applicable provider licences applies.
- Permitted: local or team-only private storage and processing for Masterclass activities; creation of derived maps, statistics, classifications, models and figures for the educational project; display of results at the 12 December 2026 Demo Day with required credits.
- Prohibited: commercial use of the data **or anything derived from it**, including company products, prototypes, pitches, paid work and services; sharing original data outside the authorized group; release of trained models or training datasets outside the Masterclass. Publishing results outside the Masterclass requires written permission from both ROSPIN and AIM Space. A public website is not equivalent to an authorized Demo Day presentation. A private repository is acceptable for storage only if access is confined to the authorized Masterclass team and use is educational; prefer excluding restricted files entirely.
- Retention: delete all copies of the package data, including cloud copies and backups, by 2027-01-31 unless ROSPIN grants written permission to retain them longer. Created results (maps, figures, code) may be retained within the limits of section 3 of the Terms; retention does not grant commercial or publication rights.
- Credits: every map, figure or slide using package data must include `Data © AIM Space, provided for educational use in the ROSPIN Satellite Data Processing Masterclass 2026` and the applicable source credit from Terms section 5 / Data Guide section 13 (for Landsat 9: `Landsat 9 imagery courtesy of the U.S. Geological Survey`). Do not remove existing copyright notices or licence files.
- Landsat exception: Terms section 6 / Data Guide section 1.6 explicitly exempt a copy of the public-domain Landsat 9 scene independently downloaded from USGS EarthExplorer. The supplied folder 04 copy remains under the package terms. Independently accessed public Landsat collections through GEE are a separate acquisition route; comply with GEE service terms and document provenance. Recompute any restricted derived products from independent inputs rather than merely replacing a source label.
- Relevance: most commercial imagery covers Bucharest, with older KOMPSAT-2 scenes around Sighisoara; none of the commercial imagery is thermal. The package contains only one thermal Landsat 9 scene (2022-07-20), with native 100 m thermal sampling delivered on a 30 m grid. No need to integrate this restricted package for the Ploiesti–Brazi pilot. Recommendation: Not Suitable for the public/commercial MVP; use independently obtained public datasets subject to their own terms.
- Preliminary repository check (provided snapshot, 2026-11-24): `processing/satellite/landsat.py` uses the public GEE Landsat 8/9 collections, `processing/satellite/reference.py` uses ESA WorldCover v200, and `data/pilot/landsat/plo_001_observations.json` records the collections and OSM perimeter source. A text scan of the supplied snapshot found no explicit references to the AIM Space imagery/package identifiers searched and no raw satellite TIFF/JP2 files in the archive. This supports, but does not prove, independent provenance. The live repository, Git history, external storage and all input/output lineage still require team confirmation before public deployment.

Use independently acquired public USGS/Copernicus/NASA products for any commercial path. A data licence does not automatically grant free access to processing infrastructure. GEE noncommercial eligibility must be evaluated independently; a future paid report product may require commercial GEE or alternative processing. Permission requests: masterclass@rospin.org.

## 8. Proposed MVP priorities and handoffs

1. Retain Landsat, OSM and WorldCover. Validate the remaining Landsat facilities in RH-41.
2. Prioritize Sentinel-2 visual checks (RH-33) and preliminary candidate sites (RH-39). Use OSM and WorldCover together; do not call the resulting polygons available or buildable parcels.
3. Prioritize EEA facility matching (RH-28). If records are suitable, integrate reported attributes with provenance; missing energy values remain null.
4. Run RH-27 ECOSTRESS feasibility before deciding on RH-30. Use RH-31 only for selected multi-source data.
5. Test Hotmaps/PETA in RH-29 if capacity permits; no individual consumer demand inference.
6. Keep FIRMS, ERA5-Land and Sentinel-3 optional. Do not delay the December release for additional sensor counts.

For each actually integrated dataset, record: product/version, provider, official source URL, retrieval date, acquisition/reporting period, original units, resolution/CRS, licence URL and attribution, raw/derived file paths, processing script and validation status. Store no credentials in the repo. RH-22 must cite the final integrated subset; RH-48 must check redistribution and hosting compliance.

## 9. Licensing decisions and release controls (2026-11-25)

| Product | Licence status | Release action |
|---|---|---|
| EEA industrial reporting v16 (tabular/spatial) | CC BY 4.0 confirmed in official metadata | Record version, attribute EEA, identify modifications |
| Hotmaps total heat-demand density | CC BY 4.0 confirmed in product repository | Attribute authors, cite product, identify modifications |
| ERA5-Land hourly | CC BY 4.0 confirmed in CDS catalogue | Preserve CDS citation and Copernicus acknowledgement |
| ECOSTRESS ECO_L2G_LSTE v003 | Open sharing without restriction confirmed in NASA product catalogue | Cite product DOI; confirm other selected products separately |
| PETA 5.2 intended heat-demand layer | Exact reuse licence unresolved | Hold integration and redistribution until confirmed |
| AIM Space educational package | Restricted educational use; original Terms and Data Guide reviewed | Exclude package data and derivatives from public/commercial release; separate independent sources |

For RH-48, review the provenance of all files included in the public deployment, including derived raster exports, GeoJSON, PDF examples and screenshots. Maintain attribution in the application and generated reports. For OSM-derived datasets, assess ODbL database obligations separately from map tile service terms. Keep restricted educational data and credentials out of deployment packages. These controls are recommendations, not a completed release audit.

## 10. Remaining acceptance checks

- [x] Initial inventory and source recommendations drafted.
- [x] Official access and policy references recorded for primary sources.
- [x] Verify exact catalogue/repository licence for the candidate EEA v16, Hotmaps total density, ERA5-Land hourly and ECOSTRESS v003 LSTE products.
- [ ] Confirm PETA layer licence if selected; confirm exact versions, ancillary products and attribution at download. Exclude unconfirmed products from the release.
- [ ] Confirm actual pilot coverage, quality and matching in RH-27/RH-28/RH-29/RH-33/RH-35/RH-39/RH-41 as applicable.
- [x] Review original ROSPIN/AIM Terms of Use and Data Guide.
- [x] Preliminary provenance inspection of the supplied repository snapshot.
- [ ] Confirm independent acquisition and complete production data lineage, Git history and deployment assets with the team before RH-48 release.
- [ ] Team agrees on MVP dataset selection and records decision/date.

The inventory does not assert new integrations, confirmed heat supply, verified land availability or measurable commercial impact.
