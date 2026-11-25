# RH-9 / RH-10 — Landsat processing pipeline și anomalii termice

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
  reference.py       zona de referință + teste pe zile (RH-10.1–10.4)
  anomaly.py         anomalia pe toate observațiile + satellite_analysis (RH-10)
  before_after.py    validare: anomalia înainte/după oprirea unei fabrici, cu martor
processing/pilot/
  build_facility_json.py   regenerează facilities.json, preluând rezultatul RH-10
  mark_verified.py         marchează coordonata/perimetrul ca verificate vizual
data/pilot/
  aoi/plo_001_reference_ring.geojson      inelul de referință (RH-10)
  aoi/plo_001_reference_built.geojson     celulele „construite” folosite ca referință
  landsat/plo_001_anomalies.csv/.json     anomalia pe fiecare observație (RH-10)
  landsat/plo_001_satellite_analysis.json rezultatul final RH-10 (SatelliteAnalysis)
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

---

# RH-10 — Anomalii termice

Status: implementat și rulat pentru **plo_001 — Petrobrazi** (17.11.2026). Rezultatul ajunge în `data/pilot/facilities.json`, de unde e servit de `GET /facilities/plo_001/thermal`.

## 8. Rulare

| Pas | Comandă | Ce face |
|---|---|---|
| RH-10.1 | `python -m processing.satellite.reference --project <ID>` | construiește zona de referință, afișează ce teren conține și o salvează pentru verificare în geojson.io |
| test | `python -m processing.satellite.reference --project <ID> --seasons --quiet` | compară fabrica cu referința pe cea mai senină zi din fiecare anotimp |
| **RH-10** | `python -m processing.satellite.anomaly --project <ID>` | **calculează anomalia pe toate observațiile utilizabile și regenerează `facilities.json`** |

Ordinea: `run_pipeline` (RH-9) → `anomaly` (RH-10). Scriptul `anomaly` citește observațiile utilizabile din `data/pilot/landsat/<id>_observations.csv`.

Opțiuni pentru `anomaly`: `--facility plo_00X`, `--threshold 1.0` (pragul în °C), `--no-update-facility`. Cu ultima opțiune, `facilities.json` nu se modifică, iar rezultatul se salvează ca `<id>_satellite_analysis_draft.json`; ciorna nu e preluată de `build_facility_json`, deci nu ajunge în API.

## 9. Metodă

1. **Zona fabricii:** zona de analiză din RH-9 (305 ha).
2. **Zona de referință:** un inel situat între **500 m și 2 km** de conturul fabricii. Din inel se scot fabricile-pilot (plus 100 m în jurul lor) și apa. Inelul începe la 500 m ca să nu prindă căldura scursă din fabrică, având în vedere pixelul termic de 100 m.
3. **Referința principală, „built”:** doar celulele de 100 m construite în proporție de cel puțin 50%, după harta ESA WorldCover 2021 (clasa 50). Pentru Petrobrazi, asta înseamnă 296 ha de sate: Negoiești, Popești, Brazii de Sus/Jos, Tătărani și Bărcănești. Am ales așa ca să comparăm fabrica cu suprafețe asemănătoare, care se încălzesc tot de la soare: acoperișuri și drumuri.
4. **Referința secundară, „land”:** tot terenul din inel. O raportăm doar informativ. Nu o folosim pentru rezultate, pentru că variază puternic cu calendarul agricol: după recoltare, miriștea se încinge aproape ca asfaltul.
5. **Anomalia unei observații:** `p99(fabrică) − p99(sate)`, calculată din aceeași scenă Landsat. Comparăm cel mai cald 1% din fiecare zonă, adică ~3 pixeli termici în fabrică.
   - De ce nu mediana: mediana fabricii e dominată de rezervoare, triajul de cale ferată și o pădure. Instalațiile calde ocupă doar câteva hectare.
   - Testele pe medie și pe p90 nu au arătat niciun semnal iarna (rezultatele se pot verifica în CSV).
6. **`hot_fraction`:** fracția din fabrică mai caldă decât p99 al satelor. Fără surse proprii de căldură, valoarea așteptată este ~0,01.
7. **Observație anomală:** `anomaly_p99_c ≥ +1,0 °C`. Pragul e ales din date: primăvara și toamna, când nu se vede nicio sursă, anomalia fluctuează între aproximativ −2 și 0 °C.
8. **Observație utilizabilă:** cel puțin 50% pixeli curați atât în fabrică, cât și în referință.
9. **`data_confidence`:**
   - `high`: n ≥ 60, frecvența ≥ 0,5 și anomalia medie ≥ +1,0 °C în cel puțin 3 anotimpuri (fiecare cu ≥ 3 observații);
   - `medium`: n ≥ 30 și anomalia medie ≥ +0,5 °C în cel puțin 2 anotimpuri;
   - `low`: în celelalte cazuri, cu n ≥ 10;
   - `unknown`: n < 10.

## 10. Rezultate plo_001 (17.11.2026)

152 de observații primite din RH-9, dintre care **147 utilizabile**. Celelalte 5 au avut referința acoperită de nori.

| Anotimp | n | Anomalie medie p99 | Frecvență ≥ +1 °C | hot% mediu |
|---|---|---|---|---|
| iarnă | 11 | **+1,29 °C** | **0,73** | 4,9% |
| primăvară | 31 | +0,38 °C | 0,29 | 4,3% |
| vară | 65 | +0,47 °C | 0,29 | 7,7% |
| toamnă | 40 | −0,34 °C | 0,00 | 1,0% |

**`satellite_analysis`:** `valid_observations` = 147, `mean_anomaly_c` = +0,29, `anomaly_frequency` = 0,245, `data_confidence` = **low**. Perioada: 2023-03-18 → 2026-11-13.

**Interpretare:** Petrobrazi are o anomalie termică **slabă, dar repetată**, clară mai ales **iarna** (8 din 11 observații). Iarna încălzirea solară e mică, deci sursele proprii ale instalațiilor ies în evidență. În celelalte anotimpuri semnalul e amestecat cu încălzirea de la soare a suprafețelor industriale sau nu se vede deloc.

> ⚠️ Pentru frontend: media pe tot anul (+0,29 °C) ascunde efectul anotimpurilor. Defalcarea pe anotimpuri e în `quality_notes` și ar trebui afișată lângă cifră.

## 11. Limitări RH-10

1. **Puține observații de iarnă (11).** Concluzia principală se sprijină pe ele.
2. **Pragul de +1 °C e aproape de fluctuația naturală** (−2 … 0 °C în anotimpurile fără semnal). O singură observație anomală nu dovedește nimic; doar frecvența e informativă.
3. **Referința „built” e tot o aproximare.** Satele au case încălzite iarna, ceea ce micșorează anomalia de iarnă, și au grădini în aceleași pătrate de 100 m. Pe hartă au apărut și 2–3 fâșii mici, posibil feroviare sau industriale (gara/depozitul Brazi), care nu au fost scoase.
4. **Firmele mai mici din inel**, care nu sunt pe lista-pilot, nu sunt excluse. Ele pot încălzi referința, deci anomalia poate ieși subestimată (eroare în direcția prudentă).
5. **p99 = ~3 pixeli termici.** Măsura e sensibilă la pixeli izolați, cum ar fi o flacără de faclă, un acoperiș metalic sau o pată de nor nedetectată.
6. **Incertitudinea USGS (în medie 3,5 K pe pixel peste toate observațiile utilizabile; iarna ~5–6 K)** e mai mare decât anomaliile găsite. Concluzia se bazează pe repetarea semnalului în multe observații, nu pe valori individuale.
7. **WorldCover este din 2021,** iar construcțiile noi din 2022–2026 nu apar în hartă.
8. **Anomalia de temperatură ≠ căldură recuperabilă.** Din aceste valori nu se derivă MW sau MWh.
9. **Parcuri fotovoltaice în rafinării.** OMV Petrom a anunțat un parc de ~7 MW pe ~11 ha în perimetrul Petrobrazi (Forbes România), iar Petrotel are un parc fotovoltaic pe platforma rafinăriei. Panourile se încing vara și pot contribui la p99 indiferent de activitatea industrială. Nu au fost excluse din zona de analiză; anomaliile de vară trebuie interpretate cu prudență.
10. **Valorile absolute nu se compară între fabrici.** Referința depinde de vecinătate: sate la Petrobrazi, cartierele orașului Ploiești la Petrotel. De exemplu, la Petrotel anomalia de vară e −2,4 °C, din cauza insulei de căldură urbane din referință. Comparațiile corecte se fac pe aceeași fabrică, în timp (vezi secțiunea 12).

## 12. Validare: Petrotel (plo_004) înainte și după oprire

**Ideea:** rafinăria Petrotel-Lukoil a fost oprită pentru revizie pe 17.10.2025 și n-a mai repornit până în noiembrie 2026, din cauza sancțiunilor. Instalațiile și materialele au rămas aceleași, dar nu au mai produs căldură. Dacă metoda detectează activitatea industrială, anomalia trebuie să scadă după oprire. Martorul este Petrobrazi (plo_001), care a funcționat continuu: pe el se vede efectul vremii diferite de la un an la altul.

**Perioade:**
- funcționare: 2023-01-01 → 2025-09-30;
- oprire: 2025-11-01 → 2026-10-31.

Lunile de tranziție sunt excluse: octombrie 2025 (revizia) și noiembrie 2026, când CET-ul Petrotel a fost repornit.

**Rulare:**
```bash
python -m processing.satellite.anomaly --project <ID> --facility plo_004 --no-update-facility
python -m processing.satellite.before_after            # implicit: --test plo_004 --control plo_001
```
Pentru p se folosește un test de permutare bilateral (10 000 de permutări, seed 42). Rezultatul se salvează în `data/pilot/landsat/before_after_plo_004_vs_plo_001.json`.

**Rezultate (actualizate 25.11.2026, după RH-33)** — anomalia p99 medie, în °C. AOI-ul Petrotel **exclude parcul fotovoltaic** din incintă (vezi mai jos și `processing/sentinel2/README.md`):

| | Petrotel pornit → oprit | Δ (p) | Petrobrazi, aceleași perioade | Δ (p) | Diferență netă |
|---|---|---|---|---|---|
| iarnă | +1,12 → −0,31 (n 15/3) | **−1,43** (0,043) | +1,18 → +1,78 (n 9/2) | +0,60 (0,11) | **−2,03** |
| primăvară | −2,40 → −2,37 | +0,02 (0,97) | +0,08 → +0,93 | +0,85 (0,032) | −0,83 |
| vară | −2,53 → −3,84 | **−1,31** (<0,001) | +0,35 → +0,83 | +0,48 (0,29) | **−1,79** |
| toamnă | −0,67 → −1,90 | **−1,23** (<0,001) | −0,25 → −0,65 | −0,40 (0,15) | −0,83 |
| **tot anul** | −1,53 → −2,63 (n 102/40) | **−1,10** (<0,001) | +0,22 → +0,50 (n 104/40) | +0,28 (0,25) | **−1,38** |

hot% la Petrotel: iarna 9,4% → 0,4% (p = 0,067); pe tot anul 1,5% → 0,0% (p = 0,026). La Petrobrazi, hot% pe tot anul a rămas neschimbat: 5,0% → 5,0%.

**Efectul excluderii parcului fotovoltaic (RH-33).** Verificarea pe Sentinel-2 și Google a arătat un parc fotovoltaic de ~28 ha în interiorul AOI-ului Petrotel. Panourile ajung la 50–65 °C la soare și se încălzesc și când rafinăria e oprită. Am scos zona (+50 m margine) din AOI: 190,5 ha → 140,7 ha. Rezultatele vechi (17.11.2026, cu panourile în AOI) sunt păstrate în `plo_004_anomalies_with_pv.csv` și `before_after_plo_004_with_pv_vs_plo_001.json`:

| Diferență netă (°C) | iarnă | primăvară | vară | toamnă | tot anul |
|---|---|---|---|---|---|
| cu panouri (17.11) | −1,93 | −0,96 | −1,19 | −0,60 | −1,15 |
| **fără panouri (25.11)** | **−2,03** | **−0,83** | **−1,79** | **−0,83** | **−1,38** |

Efectul apare **vara** (anomalia din perioada de oprire scade de la −2,91 la −3,84 °C) și practic lipsește **iarna**, cum era de așteptat fizic: panourile încălzite de soare „mascau” o parte din oprire vara. Fără ele, scăderea de vară devine foarte clară (p < 0,001).

**Concluzie:**
- După oprire, anomalia Petrotel scade în toate anotimpurile. Scăderea e semnificativă pe tot anul, iar „punctele fierbinți” (hot%) dispar.
- La martor, anomalia nu scade.
- Diferența netă e negativă în toate cele patru anotimpuri.

Rezultatul susține ipoteza că anomalia p99 detectează **căldura asociată activității industriale**, nu doar proprietățile termice ale materialelor.

**Limitări ale validării:**
- Doar 3 observații de iarnă după oprire la Petrotel (2 la martor). Rezultatul de iarnă e fragil, iar cel mai solid e cel anual.
- S-au făcut 20 de teste, deci ~1 poate fi „semnificativ” din întâmplare (probabil primăvara la martor). Concluzia se bazează pe tiparul consecvent, nu pe valori p izolate.
- Perioada de oprire are o proporție mai mică de observații de iarnă (7% față de 15%). Estimat, asta explică ~0,2 °C din scăderea anuală (−1,10 °C).
- Scenele utilizabile au fost selectate în RH-9 cu AOI-ul vechi (190,5 ha). Cu AOI-ul nou, numărul de observații folosite s-a schimbat puțin (n 104/42 → 102/40), pentru că pe scenele parțial înnorate rămân alți pixeli valizi.
- Avem o singură fabrică și o singură oprire: e o validare încurajatoare, nu o dovadă definitivă.
- **Test viitor:** Petrotel repornește în noiembrie 2026. Dacă anomalia revine în iarna 2026/27, va fi o a doua confirmare independentă.

**Publicare (RH-41, 25.11.2026):** Petrotel e publicat **doar pentru perioada de funcționare** (până la 30.09.2025), cu note despre oprire și despre validarea de mai sus. Observațiile de după oprire rămân în `plo_004_anomalies.csv` (folosit de `before_after.py`), dar sunt marcate `usable: false` + `outside_published_period: true` în `plo_004_anomalies.json`. Vezi secțiunea 15.

Datele derivate folosesc © OpenStreetMap contributors (ODbL) și ESA WorldCover 2021 (CC BY 4.0). Atribuirea e inclusă în fișierele GeoJSON.

## 13. Rezultate plo_005 Vega (25.11.2026)

Perimetrul Vega a fost digitizat în RH-33 (nu există în OSM); batalele cu gudroane acide din
incintă sunt excluse din AOI (`data/pilot/aoi/exclusions.geojson`). AOI rămas: **16,7 ha**
(~17 pixeli termici independenți). 295 de scene, 159 utilizabile în RH-9, 150 folosite în RH-10.

| anotimp | n | anomalie p99 medie | frecvență ≥ +1 °C | hot% |
|---|---|---|---|---|
| iarnă | 20 | −1,18 °C | 0,00 | 0,0% |
| primăvară | 31 | −2,83 °C | 0,00 | 0,1% |
| vară | 59 | −2,75 °C | 0,00 | 0,0% |
| toamnă | 40 | −1,14 °C | 0,00 | 0,4% |

**Concluzie: metoda nu detectează o anomalie termică la Vega**, nici iarna (Petrobrazi: +1,29 °C
iarna). Explicații probabile: Vega nu mai prelucrează țiței din 2004, ci doar semifabricate
(bitum, solvenți), deci are puține instalații calde; AOI-ul e mic și dominat de rezervoare și
iarbă; referința e un cartier urban dens, cu acoperișuri calde. Rezultatul e o limitare reală a
Landsat (100 m) pentru instalații mici, nu o dovadă că Vega nu produce căldură reziduală.

Fără excluderea batalelor, Vega ar fi apărut anomală în 29% din observații (vara 42%, toamna
38%) — o anomalie falsă dată de suprafețele negre încălzite de soare (vezi `processing/sentinel2/README.md`).

Publicat în RH-41 ca rezultat „nicio anomalie detectabilă” (secțiunea 15).

## 14. Rezultate plo_002 CCPP Brazi și plo_003 CET Brazi (25.11.2026)

| | plo_002 CCPP Brazi | plo_003 CET Brazi |
|---|---|---|
| AOI | **4,4 ha** (~4 pixeli termici); perimetrul e **în interiorul** Petrobrazi, deci Petrobrazi nu e scăzut (`inside_perimeter_of`) | 23,2 ha; Petrobrazi și CCPP (+100 m) scăzute |
| Scene / utilizabile RH-9 / folosite RH-10 | 295 / 147 / 142 | 295 / 137 / 137 |
| iarnă | **+2,24 °C**, frecvență **0,89**, hot 47% (n = 9) | −0,76 °C, frecvență 0,00 (n = 9) |
| primăvară | −2,66 °C, 0,00 (n = 32) | −1,31 °C, 0,07 (n = 30) |
| vară | −3,18 °C, 0,00 (n = 65) | −2,31 °C, 0,02 (n = 66) |
| toamnă | −2,45 °C, 0,03 (n = 36) | −2,85 °C, 0,00 (n = 32) |
| data_confidence | low | low |

**plo_002:** semnal de iarnă puternic (8 din 9 observații de iarnă anomale), absent în rest —
același tipar ca la Petrobrazi. **Dar** AOI-ul are doar ~4 pixeli termici de 100 m și e înconjurat
de rafinărie: căldura instalațiilor Petrobrazi de la mai puțin de 100 m intră în acești pixeli.
Rezultatul arată „zona CCPP + vecinătatea din rafinărie”, **nu poate fi atribuit doar centralei**.

**plo_003:** nicio anomalie detectabilă, dar doar 9 observații de iarnă (sezonul principal al unei
termocentrale de termoficare) → **neconcludent**, nu „fără căldură”.

Corecturi de cod făcute pentru aceste rulări (nu schimbă rezultatele plo_001/plo_004/plo_005):
- `stats.build_aoi`: o fabrică aflată în interiorul altui perimetru-pilot nu mai are „părintele”
  scăzut (altfel AOI-ul plo_002 era 0 ha);
- `anomaly.fetch_raw`: dacă referința construită e complet sub nori pe o scenă, `hot_fraction`
  rămâne lipsă în loc să oprească calculul (scena e oricum marcată neutilizabilă).

## 15. Publicare RH-41 (25.11.2026)

```bash
python -m processing.satellite.publish            # toate fabricile din PUBLICATION
python -m processing.satellite.publish --facility plo_004
```

`publish.py` transformă draftul revizuit în rezultatul publicat (`<id>_satellite_analysis.json`,
citit de `build_facility_json` → `facilities.json` / API) și regenerează fișierele fabricilor.
Decizia pentru fiecare fabrică (perioada publicată și notele obligatorii pentru cititor) e scrisă
în dicționarul `PUBLICATION` din script, ca să poată fi revizuită în git. Nu face apeluri Earth Engine.

| Fabrică | Publicat | Observații | Medie p99 | Frecvență | Încredere | Notă principală |
|---|---|---|---|---|---|---|
| plo_001 Petrobrazi | da (RH-10, neschimbat) | 147 | +0,29 °C | 0,245 | low | semnal de iarnă |
| plo_002 CCPP Brazi | da | 142 | −2,53 °C | 0,063 | low | semnal de iarnă, contaminat de rafinărie (AOI 4,4 ha în Petrobrazi) |
| plo_003 CET Brazi | da | 137 | −2,12 °C | 0,022 | low | neconcludent: 9 observații de iarnă |
| plo_004 Petrotel | da, **doar până la 30.09.2025** | 102 | −1,53 °C | 0,108 | low | iarna +1,12 °C (73%); oprire validată; parc PV exclus |
| plo_005 Vega | da | 150 | −2,13 °C | 0,000 | low | nicio anomalie detectabilă; batale excluse |

Toate rezultatele au `data_confidence = low` și notele explică de ce. Media anuală e negativă la
toate fabricile noi pentru că vara referința urbană e mai caldă; semnalul industrial, unde există,
apare iarna — citiți notele pe anotimpuri, nu doar media.

Teste backend actualizate (RH-21): `test_plo_004_published_for_operating_period_only` înlocuiește
testul care cerea ca Petrotel să rămână nepublicat; `test_unpublished_observations_are_labeled_unavailable`
simulează acum o fabrică nepublicată (nu mai există una reală). Toată suita backend trece (56 teste).
