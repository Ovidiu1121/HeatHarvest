# RH-33 — Validarea perimetrelor și a utilizării terenului cu Sentinel-2

Verificăm vizual, pe imagini optice Sentinel-2 (10 m), perimetrele fabricilor-pilot și zonele
din jurul lor. Căutăm erori de contur și **suprafețe care se încălzesc la soare din alte motive
decât procesul industrial** (panouri fotovoltaice, batale, acoperișuri), pentru că ele pot
distorsiona anomaliile termice Landsat din RH-10.

> Sentinel-2 este un senzor **optic** (lumină reflectată). **Nu** măsoară temperatura.
> Rezultatele de aici sunt context spațial, nu măsurători de căldură.

## 1. Rulare (din rădăcina repository-ului)

```powershell
# imagini de vară fără nori, 2023 și 2026, cu perimetre / AOI / inel / excluderi desenate peste
python -m processing.sentinel2.s2_snapshots --project heatharvest-514719
python -m processing.sentinel2.s2_snapshots --project heatharvest-514719 --facility plo_004 --years 2023 2026

# (opțional) candidați OSM pentru panouri solare și bazine în perimetre
python -m processing.sentinel2.fetch_osm_exclusions

# anomaliile Landsat cu excluderile RH-33 aplicate (implicit) / fără ele
python -m processing.satellite.anomaly --project heatharvest-514719 --facility plo_004 --no-update-facility
python -m processing.satellite.anomaly --project heatharvest-514719 --facility plo_004 --no-update-facility --no-exclusions
python -m processing.satellite.before_after                        # rezultatul curent
python -m processing.satellite.before_after --test-tag _with_pv    # varianta veche, pentru comparație
```

## 2. Date și metodă

| Element | Detalii |
|---|---|
| Imagini | `COPERNICUS/S2_SR_HARMONIZED` (Sentinel-2 L2A), compozit **median** de vară (1 iunie – 31 august), 2023 și 2026 |
| Nori | Cloud Score+ (`GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`), pixel păstrat dacă `cs_cdf ≥ 0,60` |
| Produse | `rgb` = B4/B3/B2 (culori naturale, 10 m); `swir` = B12/B8/B4 (culori false, 20 m: vegetația apare verde, solul/acoperișurile mov) |
| Zonă afișată | pătrat de ±2,5 km în jurul punctului fabricii (acoperă inelul de referință de 2 km) |
| Verificare | fiecare observație de pe Sentinel-2 a fost confirmată pe imagini Google satellite (rezoluție mai mare) |

Imaginile (`data/pilot/sentinel2/previews/*.jpg`, ~300 KB fiecare) sunt **previzualizări de lucru
și nu se urcă pe GitHub**; se regenerează cu comanda de mai sus.

Pentru digitizare: thumbnail-urile sunt în proiecție geografică (lat/lon), cu centrul în punctul
fabricii, deci fiecare pixel are coordonate cunoscute. Poligoanele desenate pe ele au o
incertitudine de poziție de ~10–20 m (1–2 pixeli Sentinel-2), suficient pentru pixelii termici
Landsat de 100 m.

## 3. Constatări (25.11.2026)

| Fabrică | Perimetru | Constatări | Decizie |
|---|---|---|---|
| **plo_001** Petrobrazi | OSM, corect | Pâlc de copaci în NV-ul AOI-ului: verde în vara 2023, mai degradat în vara 2026 (posibil defrișat). În inelul de referință, la V: parc logistic Negoiești (~15 hale cu acoperiș alb). Fără panouri solare vizibile. | Nicio modificare. Ambele notate ca limitări (efect mic asupra p99). |
| **plo_002** CCPP Brazi | OSM, corect | Clădirile centralei („CCPP Brazi” pe Google) sunt în dreptunghiul OSM din colțul NV al rafinăriei. | Perimetru marcat verificat vizual. |
| **plo_003** CET Brazi | OSM, plauzibil | Clădiri tipice de termocentrală, lipite de rafinărie la N. | Perimetru marcat verificat vizual (doar Sentinel-2). |
| **plo_004** Petrotel | OSM, cu o „coadă” îngustă spre S (cale ferată/conductă) | **Parc fotovoltaic de ~28 ha în interiorul AOI** (≥ 4 blocuri de panouri, confirmat pe Google). Parcelele închise din SE-ul inelului sunt vegetație (verzi pe SWIR), nu panouri. | **Parcul solar exclus din AOI.** Coada nu afectează AOI-ul (eliminată de marginea de 50 m). |
| **plo_005** Vega | **lipsea** (OSM nu are contur) | Rafinărie compactă: rezervoare la N, instalații la S, **batale cu gudroane acide** la NE (în ecologizare). Batal Vega (SE) e în afara gardului. | **Perimetru digitizat (~55 ha).** Batalele din incintă (~19 ha) marcate ca zonă de exclus. |

## 4. Fișiere produse / modificate

| Fișier | Conținut |
|---|---|
| `data/pilot/perimeters.geojson` | + perimetrul plo_005 (digitizat, `perimeter_status = digitized_2026-11-25_from_sentinel2_visually_checked_by_Stefi`); plo_002 și plo_003 marcate verificate vizual |
| `data/pilot/aoi/exclusions.geojson` | zonele de exclus din AOI: `plo_004 solar` (27,6 ha), `plo_005 lagoon` (19,2 ha), cu sursă și motiv |
| `data/pilot/aoi/plo_004_aoi.geojson` | AOI-ul Petrotel recalculat fără parcul solar (190,5 → 140,7 ha) |
| `data/pilot/landsat/plo_004_anomalies.*`, `plo_004_satellite_analysis_draft.json`, `before_after_plo_004_vs_plo_001.json` | rezultatele RH-10 refăcute cu excluderea |
| `data/pilot/landsat/plo_004_anomalies_with_pv.csv`, `before_after_plo_004_with_pv_vs_plo_001.json` | rezultatele vechi (cu panourile în AOI), păstrate pentru comparație |
| `data/pilot/aoi/plo_005_aoi.geojson`, `data/pilot/landsat/plo_005_*` | prima analiză Landsat Vega (RH-9/RH-10), cu batalele excluse; `plo_005_anomalies_with_lagoons.csv` = test de sensibilitate |

Excluderea e aplicată automat de `processing/satellite/stats.py → build_aoi()`: zona din
`exclusions.geojson` + 50 m (aceeași bandă ca marginea fabricii) e scăzută din AOI. Informația
apare în `aoi.excluded_areas` în fișierele de ieșire. `--no-exclusions` reface metoda veche.

## 5. Efect asupra rezultatelor termice

Testul de validare Petrotel (oprire 10.2025 → 10.2026, martor Petrobrazi), diferența netă a
anomaliei p99:

| °C | iarnă | primăvară | vară | toamnă | tot anul |
|---|---|---|---|---|---|
| cu panouri în AOI | −1,93 | −0,96 | −1,19 | −0,60 | −1,15 |
| **fără panouri (RH-33)** | **−2,03** | **−0,83** | **−1,79** | **−0,83** | **−1,38** |

Panourile încălzite de soare „mascau” vara o parte din efectul opririi (anomalia de vară din
perioada de oprire: −2,91 → −3,84 °C fără ele). Iarna efectul lipsește, cum e de așteptat fizic.
Detalii: `processing/satellite/README.md`, secțiunea 12.

**Vega (plo_005)** — prima analiză Landsat (RH-9/RH-10, 25.11.2026), AOI 16,7 ha, 150 de
observații utilizabile. Am rulat-o cu și fără batale în AOI:

| Anomalie p99 medie (frecvență ≥ +1 °C) | iarnă | primăvară | vară | toamnă |
|---|---|---|---|---|
| cu batale în AOI | −1,12 (0,00) | −1,37 (0,07) | −0,28 (**0,42**) | +0,58 (**0,38**) |
| **fără batale (RH-33)** | **−1,18 (0,00)** | **−2,83 (0,00)** | **−2,75 (0,00)** | **−1,14 (0,00)** |

Cu batalele incluse, Vega ar fi apărut „anomală” în 29% din observații, aproape numai în
sezonul cald. Excluzându-le, semnalul dispare complet, iar iarna (soare slab) rezultatul e
practic identic. Deci „căldura” venea de la batalele negre încălzite de soare, nu din proces:
**fără RH-33 am fi raportat o anomalie falsă.** Varianta cu batale e păstrată în
`plo_005_anomalies_with_lagoons.csv`.

**Petrobrazi (plo_001) nu se schimbă** — nu are zone excluse, rezultatul publicat rămâne valabil.

## 6. Limitări

1. Verificare vizuală la 10 m: obiecte mici (panouri pe acoperișuri, rezervoare izolate) pot scăpa.
2. Perimetrul Vega și zonele excluse sunt digitizate manual (~10–20 m incertitudine), fără o sursă oficială de contur.
3. Excluderea folosește doar parcuri solare și batale confirmate vizual. Alte suprafețe calde la soare (acoperișuri negre, depozite de cocs — ex. zona neagră din vestul Petrotel) rămân în AOI; ele sunt și parte din procesul industrial și nu pot fi separate fără date suplimentare.
4. Schimbările din inelele de referință (ex. halele albe din Negoiești, care pot coborî ușor p99-ul de referință) sunt doar documentate, nu corectate. Nu am modificat zonele de referință.
5. `fetch_osm_exclusions.py`: pe 25.11.2026 serverele Overpass au fost indisponibile; candidații OSM nu au putut fi comparați cu digitizarea. Se poate rula ulterior ca verificare încrucișată.
6. Imaginile Google folosite la verificare nu au dată afișată; pot fi mai vechi decât Sentinel-2 2026.

## 7. Atribuire

Conține date Copernicus Sentinel-2 modificate (2023, 2026), procesate în Google Earth Engine.
Perimetrele plo_001–plo_004: © OpenStreetMap contributors, ODbL 1.0. Contururile plo_005 și
zonele excluse: digitizate de echipa HeatHarvest pe imagini Sentinel-2.
