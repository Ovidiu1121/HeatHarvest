# HeatHarvest ML experiments

This folder contains a small, unsupervised ML experiment using HeatHarvest's
existing Landsat observations. It trains an Isolation Forest to flag unusual
combinations of facility-minus-reference temperature contrasts and
`hot_fraction`. Month-of-year is encoded cyclically to provide seasonal context.

The model uses only rows marked `usable=True` in
`data/pilot/landsat/<facility>_anomalies.csv`. It does not use the `anomalous`
column as a feature or as a training label. That column is used only for a
descriptive overlap count when the script runs.

## Run

From the repository root in PowerShell:

```powershell
backend\.venv\Scripts\python.exe -m pip install -r data\ML\requirements.txt
backend\.venv\Scripts\python.exe data\ML\train_anomaly_detector.py
```

By default, the script reads `data/pilot/landsat/plo_001_anomalies.csv` and
writes:

- `data/ML_test/output/plo_001_isolation_forest.joblib` — fitted model and feature
  metadata.
- `data/ML_test/output/plo_001_scored.csv` — original rows with `ml_outlier` and
  `ml_anomaly_score` added for usable observations.

Choose another facility or file with `--facility`, `--input`, and
`--output-dir`. The corresponding facility anomaly CSV must already exist.

## Interpretation and limitations

This is an unsupervised outlier detector, not a classifier of waste heat or a
prediction of recoverable energy. Its outlier score identifies observations
that are unusual relative to this training sample; clouds, measurement noise,
seasonality, or other effects can also produce unusual values. The model is fit
and scored on the same small dataset, so its outputs are exploratory and are
not an independent validation result.

The default Petrobrazi file has only about 147 usable observations. Validate
against manually reviewed observations and data from additional facilities
before using scores in the API, consumer ranking, or any decision-making.
Published RH-10 results and the existing API behavior remain unchanged.

## Monthly thermal-demand forecast benchmark

The second experiment is a supervised regression model for forecasting the
next month's metered thermal use (hot water or steam) for a building that
already has meter history. It is trained on actual hourly meter readings from
the Building Data Genome Project 2 (BDG2), a dataset of non-residential
buildings covering 2016–2017. The input combines building metadata, month of
year, and the previous month's actual meter reading. Separate models are fit
for hot-water and steam meters because their readings are different meter
types.

This is **not** a Ploiești-trained demand model and cannot estimate an
unmetered consumer from its category and area alone. It is a prototype for a
useful future HeatHarvest capability: estimating a metered consumer's
near-term demand profile. Local meter or energy-audit data would be needed
before applying it to local candidates or ranking them.

### Download and train

From the repository root in PowerShell:

```powershell
backend\.venv\Scripts\python.exe data\ML\download_bdg2.py
backend\.venv\Scripts\python.exe data\ML\train_heat_demand_forecast.py
```

The downloader fetches only the building metadata and cleaned hot-water and
steam meter files needed for this experiment. It verifies each download's
published file size and SHA-256 digest. The source files are stored under
`data/ML_test/source_data/` and are excluded from Git.

Training uses 2016 monthly readings. Evaluation is a chronological 2017
holdout: each forecast uses the actual previous month's reading, as it would
in a rolling monthly forecast. The script compares tree-ensemble models against
a simple "repeat last month" baseline and writes:

- `data/ML_test/output/heat_demand_forecast/evaluation.json`
- `data/ML_test/output/heat_demand_forecast/2017_holdout_predictions.csv`
- one `.joblib` model per meter type

The target and reported errors use the dataset's monthly kWh meter readings.
The evaluation tests future-month forecasts for buildings present in both
years; it does not validate transfer to unseen buildings or Romanian consumers.
The 2017 period was also inspected while comparing model variants during
development, so the reported scores are exploratory rather than a pristine,
independent final test. The generated JSON records this caveat.

The current run produced 1,781 training months and 2,106 holdout months for
hot-water meters; and 3,375 training months and 3,936 holdout months for steam
meters. The compact models' MAE was lower than the repeat-last-month baseline
by 19.4% for hot-water and 8.0% for steam in this development evaluation. These
results are not evidence that the models will perform similarly in Ploiești.

### Data source and attribution

Miller, C. et al. (2020), _The Building Data Genome Project 2, energy meter
data from the ASHRAE Great Energy Predictor III competition_, Scientific Data
7, 368. Dataset DOI: [10.5281/zenodo.3887306](https://doi.org/10.5281/zenodo.3887306).
BDG2 contains hourly 2016–2017 readings from 3,053 meters in 1,636
non-residential buildings, including hot-water and steam meters, with
building metadata. The Zenodo record lists the dataset under CC BY 4.0; retain
this attribution when reusing the dataset or its outputs.
