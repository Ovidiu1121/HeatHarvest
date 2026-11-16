# RH-5 — Amplasamente-pilot: surse și incertitudini

*Ultima actualizare: 16.11.2026 — status: **selecție documentată; coordonatele și perimetrele necesită validare vizuală înainte de RH-9***

## 1. Regiunea-pilot: Ploiești–Brazi (jud. Prahova)

De ce am ales această zonă:

- Are o concentrare mare de instalații cu temperatură ridicată (rafinării, centrale pe gaz, CET) pe o rază de ~10 km. Astfel acoperim toate amplasamentele cu câteva scene Landsat.
- Există și consumatori de căldură reali în zonă, nu doar ipotetici: sistemul de termoficare din Ploiești are peste 130.000 de abonați, iar CET Brazi a avut avarii repetate. Asta ajută la RH-11.
- Avem un **posibil caz de comparație temporală**: rafinăria Petrotel-Lukoil a avut o perioadă de oprire după octombrie 2025, dar în noiembrie 2026 au fost raportate operațiuni de repornire. Comparația termică are sens numai pentru intervale cu statut operațional documentat.

Disponibilitatea Landsat **nu a fost încă verificată** și rămâne subtaskul 6, care se face în GEE la începutul RH-9. Pentru fiecare punct trebuie confirmate: path/row WRS-2, numărul de scene L8/L9 C2 L2 și procentul de nori.

## 2. Amplasamente

| ID | Nume | Sector | Operator | Stare | Rol în pilot |
|---|---|---|---|---|---|
| plo_001 | Rafinăria Petrobrazi | Rafinare petrol | OMV Petrom | activă | **pilot principal (primul test complet)** |
| plo_002 | Centrala CCGT Petrom Brazi (860 MW) | Producere energie, gaz | OMV Petrom | activă | vecin în cluster |
| plo_003 | CET Brazi | Cogenerare / termoficare, gaz | Termo Ploiești | activă | vecin în cluster |
| plo_004 | Rafinăria Petrotel-Lukoil | Rafinare petrol | Petrotel-Lukoil (insolvență) | **repornire anunțată în 11/2026; funcționare completă neconfirmată** | posibil caz de comparație istorică |
| plo_005 | Rafinăria Vega | Rafinare (bitum, solvenți) | Rompetrol Rafinare | activă | caz la scară mică |

### plo_001 — Rafinăria Petrobrazi
- Capacitatea anuală de procesare este de 4,5 milioane tone. Rafinăria acoperă ~35% din necesarul de carburanți al României. — https://omvpetrom.com/en/our-business/downstream-oil/petrobrazi-refinery
- Suprafață: 520 ha. Din 2003 are propria centrală de cogenerare. — https://en.wikipedia.org/wiki/Petrobrazi_Refinery
- Coordonate: **44.87167, 26.00750** (Wikipedia, infobox).
- ⚠️ Atlasul inzonex/Climate TRACE dă 44.79835, 24.93267. Punctul acesta este la **~85 km** distanță și este clar greșit. Nu îl folosim. Exemplul arată de ce verificăm coordonatele din cel puțin două surse.

### plo_002 — Centrala electrică în ciclu combinat Petrom Brazi
- 860 MW: 2 turbine pe gaz × 290 MW și 1 turbină cu abur × 310 MW. În funcțiune comercială din 1 august 2012. — https://www.omvpetrom.com/downloads/2018/09/215358fd-46d2-4351-99d1-960e526f1c7f/brazi-power-plant.pdf
- Este adiacentă rafinăriei Petrobrazi. Pe lângă electricitate, poate livra încă 100 MW termici sub formă de abur tehnologic către rafinărie. — https://www.powermag.com/combined-cycle-power-plant-brazi-brazi-romania/
- Producție raportată: 5,01 TWh în 2022 → `reported_electricity_mwh_per_year = 5010000`, `report_year = 2022`. — https://www.economica.net/?p=651175 *(presă care citează rezultatele Petrom; de înlocuit cu raportul anual Petrom dacă îl găsim)*
- Coordonate: **44.880334, 25.99896**, marcate „exact” de GEM. — https://www.gem.wiki/Petrom_Brazi_power_station. Global Power Plant Database dă 44.8802, 25.9988, la ~15 m distanță.
- În OSM există poligonul „CET 2 Brazi” (way 557999988, power=plant). — https://www.openstreetmap.org/way/557999988

### plo_003 — CET Brazi (Termo Ploiești)
- Operatori: Dalkia/Veolia Energie Prahova în perioada 2004–2022. Din 2022 centrala este operată de Termo Ploiești. — https://en.wikipedia.org/wiki/Brazi_Power_Station
- GEM: proprietar Termo Ploiești SRL. Unități pe gaz, toate CHP: 2 × 105 MW, 1 × 50 MW și o turbină pe gaz de 26 MW din 2010. — https://gem.wiki/Brazi_power_station
- Coordonate: **44.88306, 26.00915** (GEM, „exact”).
- ⚠️ Capacitatea **activă** reală este incertă. Wikipedia indică doar 130 MW operaționali, GEM indică ≥286 MW, iar presa locală menționează că funcționa un singur cazan de apă fierbinte (CAF 2). Nu folosim capacitatea în calcule.
- Adresa din documentele de achiziție: comuna Brazi, sat Brazii de Sus, str. Trandafirilor nr. 89. — https://ted.europa.eu/en/notice/140613-2026/pdf

### plo_004 — Rafinăria Petrotel-Lukoil
- Fondată în 1904. Suprafață 380 ha, coș de 120 m. Coordonate Wikipedia **44.94639, 26.08139**. — https://en.wikipedia.org/wiki/Petrotel_Lukoil_Refinery
- Capacitate ~2,4 mil. t/an. — https://petrotel.lukoil.com/en/About/History
- A fost raportată o oprire începând din octombrie 2025 și intrarea în insolvență în august 2026. În noiembrie 2026, administratorul special a anunțat procesul de repornire și livrări planificate; funcționarea completă și intervalele exacte trebuie confirmate înainte de o analiză înainte/după. — https://www.mediafax.ro/economic/eugene-maniakhine-administrator-special-al-rafinariei-petrotel-lukoil-primul-interviu-de-la-sosirea-in-romania-ne-dorim-ca-petrotel-sa-isi-reia-activitatea-cat-mai-curand-posibil-23816611 ; https://www.dcbusiness.ro/rafinaria-lukoil-promite-primele-livrari-ce-nu-se-leaga-inca-in-calendarul-repornirii_701835.html
- Comparație între surse: Climate TRACE 44.94501, 26.07709 (la 0,37 km); centrala Lukoil Ploiești din GEM 44.9474, 26.0862 (la 0,39 km). Pentru un amplasament de 380 ha, aceste diferențe sunt rezonabile.
- **Utilizare:** posibil studiu de comparație între perioade istorice, după verificarea surselor despre funcționarea instalației pe fiecare interval. **Nu** tratăm automat întreaga perioadă nov. 2025–prezent ca perioadă de oprire și nu clasăm fabrica drept oportunitate fără confirmarea statutului.

### plo_005 — Rafinăria Vega (Ploiești)
- Capacitate de procesare ~350.000 t/an. Este singurul producător de bitum din România. — https://en.wikipedia.org/wiki/Vega_Refinery
- Coordonate Wikipedia **44.963306, 26.024083**. Climate TRACE dă 44.96226, 26.02443, la 0,12 km.
- Nu mai procesează țiței din 2004. Este integrată cu Petromidia. — https://rompetrol-rafinare.kmginternational.com/en/rompetrol-rafinare/vega-refinery
- Este în interiorul orașului, așa că semnalul termic poate fi amestecat cu insula de căldură urbană. Din acest motiv o folosim ca test de sensibilitate.

## 3. Coordonate și perimetre

| ID | lat, lon folosite | Sursă | A doua sursă | Diferență |
|---|---|---|---|---|
| plo_001 | 44.87167, 26.00750 | Wikipedia | (Climate TRACE greșit) | — |
| plo_002 | 44.880334, 25.99896 | GEM | GPPD 44.8802, 25.9988 | ~0,02 km |
| plo_003 | 44.88306, 26.00915 | GEM | — | — |
| plo_004 | 44.94639, 26.08139 | Wikipedia | Climate TRACE | 0,37 km |
| plo_005 | 44.963306, 26.024083 | Wikipedia | Climate TRACE | 0,12 km |

Toate coordonatele sunt WGS84 (EPSG:4326), în grade zecimale.

**Statut:** coordonatele sunt preluate din surse publice, dar **încă neverificate vizual pe imagine**. Fiecare punct trebuie confirmat pe un fundal satelitar (GEE sau Google Satellite) și trebuie să cadă în interiorul instalației.

**Perimetre (subtask 5):** perimetrele se generează cu `processing/pilot/fetch_osm_perimeters.py`, din poligoanele OpenStreetMap care conțin punctul. Toate perimetrele rezultate au statutul `candidate_from_osm_needs_visual_check`. Datele sunt © OpenStreetMap contributors, licență ODbL.

## 4. Incertitudini importante pentru RH-9 / RH-10

1. **Clusterul Brazi:** plo_001, plo_002 și plo_003 sunt la doar 0,9–1,3 km unul de altul. Pixelul termic Landsat are o rezoluție nativă de 100 m, livrat la 30 m. Pixelii de la marginea perimetrelor se pot amesteca între ei. Zona de referință pentru oricare dintre cele trei **trebuie să le excludă pe toate trei**, nu doar fabrica analizată.
2. **Perimetre:** dacă poligonul OSM ales este o zonă industrială generală, temperatura medie va fi „diluată”. Preferăm poligonul specific instalației.
3. **Starea operațională se schimbă în timp.** Exemple: Petrotel a avut oprire și repornire raportată, centrala Brazi a avut opriri pentru revizie (martie–mai 2023), iar CET Brazi a avut avarii. Observațiile din aceste perioade trebuie marcate în `quality_notes`, nu tratate ca zgomot.
4. **Date industriale:** am completat doar valoarea raportată pentru plo_002 (electricitate). Nu am găsit date publice despre căldura reziduală. Câmpurile `reported_heat_mwh_per_year` rămân `null`.
5. **Temperatura de suprafață ≠ căldură recuperabilă.** Nicio valoare din acest fișier nu se transformă în MW/MWh.

## 5. Cum se regenerează fișierele

```bash
# din rădăcina repository-ului
python processing/pilot/build_facility_json.py      # CSV -> JSON validat cu modelul Facility
python processing/pilot/fetch_osm_perimeters.py     # perimetre candidate din OSM (necesită internet)
```

## 6. Ce rămâne pentru RH-9 (nu blochează selecția RH-5)

- Verificare vizuală a fiecărei coordonate și a contururilor industriale; punctele și poligoanele OSM sunt deocamdată candidate.
- Confirmarea scenelor Landsat cu produs Surface Temperature valid și alegerea perimetrului de analiză pentru `plo_001`.
- Verificarea cronologiei operaționale Petrotel înaintea oricărei comparații termice între perioade.

Această documentație susține **selecția amplasamentelor**, nu certifică valori de căldură recuperabilă.
