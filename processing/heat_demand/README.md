# RH-29 offline reproduction

Run from the repository root. Reuse an environment with the GIS packages already used for RH-39. Tested with NumPy 2.3.5, Rasterio 1.5.0, PyProj 3.7.2 and Shapely 2.1.2. No new runtime application dependencies are needed.

```powershell
python processing/heat_demand/analyze_rh29.py --out "$env:TEMP\rh29-check"
```

Default inputs: three pilot TIFFs in `data/research/rh29_hotmaps`, the published five-feature district subset and existing RH-39 boundary and facility catalog. Use the Python environment with the above GIS libraries installed. If these are installed in the backend venv, replace `python` with `.\backend\.venv\Scripts\python.exe`.

Repeat full spatial selection from original local downloads:

```powershell
python processing/heat_demand/analyze_rh29.py --district "C:\Rospin\D5_1_District_Heating_Areas.geojson" --industry "C:\Rospin\D5_1_Industry_Dataset_With_Demand_Data.csv" --out "$env:TEMP\rh29-full-check"
```

The full CSV is optional and not distributed. Download original files using assessment links if necessary. Keep the selected-area Hotmaps exports on their original grid; do not resample. Compare the generated summary and GeoJSON with the committed research outputs. The validation JSON contains input record counts, which differ when using the five-feature subset; industrial counts are absent without the optional CSV. Pilot baseline: 12,009 positive cells; 1,094.970032 GWh/year total; five DH areas totaling 537.599722 GWh/year; three industry points if the full CSV is supplied. Results depend on matching RH-39 geometry and source snapshots. The script does not regenerate European demand models. It does not modify the API, consumer inventory, ranking or frontend. Use a separate output directory. See `data/research/RH-29-ATTRIBUTION.md`.
