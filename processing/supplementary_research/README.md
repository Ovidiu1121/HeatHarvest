# RH-35 supplementary research reproduction

Research-only scripts; no runtime integration. From the repository root, use an environment with pandas, numpy, shapely and pyproj (existing GIS dependencies; no new application dependencies required).

```powershell
python -m processing.supplementary_research.analyze_rh35
```

Default input is the included 81-row FIRMS rectangular subset, the original ERA5-Land export and the existing RH-27 observation inventory, RH-39 study area and facility perimeters. The script checks that the rectangular bounds contain the entire study area, validates the one-to-one ECOSTRESS join and saves outputs with hashes. The default run reproduces regional results, not the original country-wide count. To reproduce the full screening starting from the original 21,604-row archive:

```powershell
python -m processing.supplementary_research.analyze_rh35 --firms C:\Rospin\DL_FIRE_SV-C2_857632.zip
```

Keep the original download locally. `--era`, `--rh27`, `--perimeters`, `--area` and `--out` can override default paths. Reproduction depends on the same version of the RH-27 and GIS inputs; hashes in the delivered validation JSON identify the versions used in the full-archive run. Outputs are regenerated; use `--out` for a separate directory if you want to retain the initial validation file.

`RH35_ERA5Land_Context.js` is the corrected Earth Engine Code Editor script used for the actual export. It embeds the RH-27 acquisition list and pilot points. Run it with an authorized Earth Engine account, then start its CSV Drive export. Source availability can change over time, so a later extraction can differ from the archived export. No need to run it again for RH-35 delivery.

The data files and their interpretations are described in `docs/RH-35-supplementary-data-feasibility-report.md`. Missing values and negative raw accumulated quantities are preserved; the context is not a model of recoverable heat.
