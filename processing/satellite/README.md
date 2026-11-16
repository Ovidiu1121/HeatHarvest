# RH-9 — Landsat processing pipeline

Extrage **temperatura suprafeței terestre (LST)** din Landsat 8/9 pentru amplasamentele-pilot HeatHarvest, prin Google Earth Engine.

Status: implementat și rulat pentru **plo_001 — Petrobrazi** (17.11.2026). Celelalte amplasamente folosesc același cod, prin parametrul `--facility`.

> ⚠️ Landsat măsoară temperatura **suprafeței**, nu căldura recuperabilă. Nicio valoare de aici nu se transformă în MW sau MWh. Anomaliile termice (`mean_anomaly_c`, `anomaly_frequency`, `data_confidence`) se calculează în **RH-10**.

---

## 1. Instalare (o singură dată, pe fiecare laptop)

```bash
python -m pip install -r processing/satellite/requirements.txt
python -c "import ee; ee.Authenticate()"     # se deschide browserul -> Allow
```

Ai nevoie de un proiect Google Cloud înregistrat pentru Earth Engine. Pentru uz necomercial e gratuit. ID-ul proiectului îl vezi pe code.earthengine.google.com, în dreapta sus. Tokenul de autentificare se salvează în profilul utilizatorului, **nu în repository**.

Proiectul se dă cu `--project <ID>` la fiecare comandă. Ca să nu-l mai scrii de fiecare dată, setează variabila de mediu `EE_PROJECT`.

## 2. Rulare — toate comenzile din rădăcina repository-ului

| Pas | Comandă | Ce face |
|---|---|---|
| RH-9.1 | `python -m processing.satellite.facility_io --facility plo_001` | citește și verifică fabrica (CSV = JSON, model Pydantic, perimetru, vecini) |
| RH-6 | `python -m processing.satellite.ee_check --project <ID>` | testează conexiunea la Earth Engine și numără scenele |
| RH-9.3/9.4 | `python -m processing.satellite.landsat --project <ID> --date 2024-02-01` | testează măștile și conversia pe o scenă |
| RH-9.5 | `python -m processing.satellite.stats --project <ID> --date 2024-02-01` | construiește zona de analiză și calculează statistici pe o scenă |
| **RH-9.6/9.7** | `python -m processing.satellite.run_pipeline --project <ID>` | **procesează toate scenele și exportă rezultatele** |

Opțiuni pentru `run_pipeline`: `--facility plo_00X`, `--start AAAA-LL-ZZ` (implicit 2023-01-01), `--end AAAA-LL-ZZ` (exclusiv; implicit ziua de mâine).

Înainte de rulare, fabrica trebuie să aibă un contur în `data/pilot/perimeters.geojson`:
```bash
python processing/pilot/fetch_osm_perimeters.py --only plo_00X
```

## 3. Fișiere

```
processing/satellite/
  facility_io.py     citire și verificare fabrică (RH-9.1)
  ee_check.py        conexiune Earth Engine + inventar scene
  landsat.py         colecții, măști QA, conversie °C (RH-9.2–9.4)
  stats.py           zona de analiză + statistici pe scenă (RH-9.5)
  run_pipeline.py    toate scenele + export (RH-9.6–9.7)
data/pilot/
  perimeters.geojson                      contururi OSM (plo_001, plo_002, plo_003)
  aoi/plo_001_aoi.geojson                 zona de analiză efectiv folosită
  landsat/plo_001_observations.csv        un rând pe scenă
  landsat/plo_001_observations.json       aceleași date + metadatele metodei
  landsat/plo_001_satellite_summary.json  rezumat în formatul SatelliteAnalysis
```

Toate fișierele sunt text și au câțiva KB. **Nu se descarcă și nu se salvează nicio imagine satelitară.**

### Coloanele din `*_observations.csv`

| Coloană | Semnificație |
|---|---|
| `date`, `scene_center_time_utc` | data și ora trecerii satelitului (în jur de 09:00 UTC) |
| `sensor`, `scene_id`, `wrs_path`, `wrs_row` | identificarea scenei Landsat |
| `scene_cloud_cover_pct` | procentul de nori pe **toată scena** (~185 km), nu pe fabrică |
| `pixels_total`, `pixels_valid`, `valid_fraction` | pixeli de 30 m din zona de analiză; câți sunt curați |
| `quality_flag` | `good` ≥ 80% curați, `partial` 50–80%, `poor` < 50%, `no_valid_pixels` |
| `usable` | `True` pentru `good` și `partial` |
| `lst_mean_c` … `lst_std_c` | medie, mediană, p10, p90, min, max, abatere standard (°C), doar pe pixeli curați |
| `st_uncertainty_mean_k` | incertitudinea medie USGS (banda ST_QA), în Kelvin |

## 4. Metodă

1. **Date:** `LANDSAT/LC08/C02/T1_L2` și `LANDSAT/LC09/C02/T1_L2` (Collection 2, Level 2, Tier 1), banda `ST_B10`.
2. **Mască pe pixel (`QA_PIXEL`):** se elimină pixelii marcați ca fill, nor, margine de nor (dilated cloud), cirrus, umbră de nor sau zăpadă. Se elimină și pixelii cu `ST_B10 = 0`.
3. **Conversie:** `LST[°C] = DN × 0.00341802 + 149.0 − 273.15` (factorii USGS pentru C2 L2). Formula e verificată în paralel în Python.
4. **Zona de analiză:**
   - pornim de la conturul OSM al fabricii;
   - scădem conturul fabricilor-pilot vecine, lărgit cu 100 m;
   - micșorăm zona cu 50 m spre interior.

   Pentru Petrobrazi: 388 ha → **305 ha**. S-au scăzut centrala Petrom Brazi (aflată *în* conturul OSM al rafinăriei) și CET Brazi (lipit de marginea de nord).
5. **Statistici pe scenă:** se calculează pe serverul Earth Engine, la scara de 30 m.
6. **Regula de utilizare:** o scenă e utilizabilă dacă cel puțin 50% din zonă e curată. Scenele neutilizabile nu se șterg: rămân în CSV, marcate.

## 5. Rezultate plo_001 (rulare din 17.11.2026, perioada 2023-01-01 → 2026-11-17)

- **294 de scene** (L8 + L9, path 182 și 183): 132 `good`, 20 `partial`, 30 `poor`, 112 `no_valid_pixels`.
- **152 de observații utilizabile:** iarnă 13, primăvară 32, vară 67, toamnă 40.
- Mediana pe zonă variază de la 0,6 °C (iarna) la 52,4 °C (vara). Valoarea maximă a p90 este 53,9 °C, pe 17.07.2024.
- Verificare manuală pe 01.02.2024 (L8, 97% pixeli curați): mediană 4,7 °C, p90 6,0 °C, maxim 10,7 °C. Conversia DN → °C e identică în Earth Engine și în Python.

## 6. Limitări (de citit înainte de RH-10)

1. **Rezoluție:** banda termică are nativ ~100 m și e distribuită pe o grilă de 30 m. Zona de 305 ha conține doar ~305 măsurători termice independente. Instalațiile calde mici sunt „diluate” în pixelii din jur.
2. **Temperatura suprafeței ≠ căldură industrială.** Vara, toată rafinăria e încinsă de soare (asfalt, pietriș, metal): mediana pe zonă ajunge la 52 °C. Fără o zonă de referință (RH-10), valorile absolute nu spun nimic despre căldura reziduală.
3. **Masca de nori peste industrie:** penele de abur și acoperișurile foarte luminoase pot fi marcate ca nor sau zăpadă. Chiar într-o scenă senină (01.02.2024), ~7% din cercul de test a fost mascat. E posibil să pierdem tocmai pixeli fierbinți.
4. **Incertitudine:** în scena verificată din februarie 2024, incertitudinea USGS a fost ±5,3 K în medie pe zonă și ±5,7 K în punctul fabricii. Valorile pentru fiecare scenă sunt în coloana `st_uncertainty_mean_k`. Diferențele de 1–2 °C între observații separate trebuie interpretate cu grijă.
5. **Emisivitate:** produsul USGS folosește emisivitate estimată (ASTER GED + NDVI). Pentru metal, rezervoare sau suprafețe neobișnuite, eroarea poate fi mai mare decât incertitudinea raportată.
6. **Acoperire sezonieră inegală:** sunt puține observații iarna (13), adică tocmai în anotimpul în care contrastul industrial e mai ușor de văzut.
7. **Ora fixă:** toate observațiile sunt în jurul orei 09:00 UTC (~11:00–12:00 ora României). Nu avem date de noapte.
8. **Contur nevalidat oficial:** conturul OSM (386 ha) diferă de suprafața de 520 ha din surse. Conturul a fost verificat doar vizual, de echipă.
9. **Starea operațională nu e verificată pe date:** o observație dintr-o zi de revizie sau oprire arată la fel ca una normală.

## 7. Sarcini predate către RH-10

- Alegerea zonei de referință pentru fiecare scenă. Zona trebuie să excludă plo_001, plo_002 și plo_003, plus banda de 100 m din jurul lor.
- Calculul `anomaly = LST_fabrică − LST_referință` pe aceeași scenă, apoi `mean_anomaly_c` și `anomaly_frequency`.
- Calculul `data_confidence`, pe baza numărului de observații, a valorii `valid_fraction`, a incertitudinii și a consistenței.
- Completarea `satellite_analysis` în `data/pilot/facilities/plo_001.json`. RH-9 **nu** modifică acest fișier.