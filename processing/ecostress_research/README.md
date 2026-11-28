# RH-27 research-only scripts

`RH27_ECOSTRESS_Quality_Check.js` is the original quality-screen script run in the authenticated Earth Engine Code Editor. Its acquisition list and geometries are embedded to reproduce this frozen research snapshot; it is not a production pipeline. `analyze_rh27.py` is the offline postprocessor (Python 3, pandas). No Earth Engine credentials are needed for the offline run.

From the HeatHarvest repository root, with the two full original NASA TXT lists retained locally in `C:\Rospin`:

```powershell
python processing/ecostress_research/analyze_rh27.py --exports data/research/rh27_ecostress/exports --nasa-dir C:\Rospin --landsat . --output data/research/rh27_ecostress
```

`--landsat` accepts either the repository root or the original `HeatHarvest_current.zip` archive. Use the original archive if reproducing exact historical Landsat comparisons. Use the NASA list URLs in the report to obtain the sources; files may have been updated since the snapshot. Compare hashes in RH-27-validation.json before claiming exact reproducibility. Do not add global NASA lists or private credentials to Git. `exports/` contains the original and preclassified acquisition inventory and five GEE quality exports. The offline script preserves the supplied solar classification rather than recomputing it. Outputs are research data, not production backend inputs.
