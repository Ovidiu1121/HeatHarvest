---
id: kb:landsat
title: Landsat surface temperature in HeatHarvest
topics: [landsat, usgs, satellite, satelit, sensor, resolution, rezolutie, 100 m, thermal, termic]
external_processing: allowed
sources: [docs/api-contract.md#thermal-indicators, docs/RH-26-data-source-inventory.md]
reviewed: 2026-12-10
---
HeatHarvest uses USGS Landsat 8/9 Collection 2 Level-2 surface temperature, which is public-domain data. The thermal band has a nominal resolution of about 100 m, delivered on a 30 m grid, so small hot units are diluted within larger pixels.

Each usable scene is processed with the RH-10 method. The facility area (AOI) is compared with built-up surroundings in the same scene: a reference ring 500–2,000 m from the facility perimeter, limited to built-up cells (ESA WorldCover class 50, at least 50% built-up in 100 m cells), excluding neighbouring pilot facilities.

Landsat passes over at roughly the same daytime hour, so summer sunshine heats industrial roofs strongly. The signal attributable to process heat is usually clearest in winter. Quality notes on the Opportunity Analysis page list the seasonal breakdown and the per-pixel uncertainty.
