# RH-11 — Potential heat consumers (pilot Ploiești–Brazi)

Builds the list of potential **waste-heat consumers** within 10 km of the five pilot
facilities (`data/pilot/facilities.csv`). The output follows the backend `HeatConsumer`
model (`backend/app/models/facility.py`) and is the input for RH-12
(`processing/gis/radius_search.py`).

> A consumer in this list is a **potential** user of low/medium-temperature heat.
> We do **not** estimate its heat demand: no public data exists for it, and we do not
> invent energy figures (project rule).

## Pipeline

```powershell
# 1. Download candidates from OpenStreetMap (Overpass API) — cached locally
python -m processing.consumers.fetch_osm_consumers          # --refresh to ignore the cache
# 2. Apply manual verification decisions and write the final files
python -m processing.consumers.build_consumers
```

| Step | Input | Output |
|---|---|---|
| `fetch_osm_consumers.py` | `data/pilot/facilities.csv`, `perimeters.geojson`, Overpass API | `data/pilot/consumers_osm_raw.geojson` |
| `build_consumers.py` | raw file + `data/pilot/consumers_manual.csv` | `data/pilot/consumers.json` / `.csv` / `.geojson` |

The Overpass cache lives in the system temp folder (`heatharvest_osm_cache`), not in the repo.
Public Overpass servers are often overloaded (502/504/timeouts): the script tries three
servers, records failed queries in the raw file (`failed_queries`), and
`build_consumers.py` warns if the list is incomplete. Re-run until no query fails.

## Categories and OSM tags

| category | OSM tags | notes |
|---|---|---|
| `greenhouse` | `landuse=greenhouse_horticulture`, `building=greenhouse` | buildings < 500 m² (garden tunnels) removed; area from exact polygon |
| `district_heating` | `utility=heating`, name ~ "Punct termic / Termoficare" | Ploiești SACET substations |
| `hospital` | `amenity=hospital`, `healthcare=hospital` | |
| `swimming_pool` | `leisure=swimming_pool`, `water_park`, `sports_centre`+`sport=swimming` | private pools (`access=private`) and pools < 100 m² removed |
| `wastewater_treatment` | `man_made=wastewater_plant` | sludge digestion / drying |
| `drying` | `man_made=silo` | silos only — **grain drying is not confirmed** by the tag |
| `industrial` | `man_made=works`, `industrial=*` | oil, fuel, gas, storage, depot, warehouse and power plants excluded (heat sources or no heat demand) |

Other filters: objects inside a pilot facility perimeter are removed; objects farther
than 10 km from every pilot facility are removed; same-category objects closer than
200 m are merged (the larger / named one is kept).

`area_m2` is indicative only. `area_source` says how it was computed:
`polygon` = exact shape, `bbox` = bounding box (can strongly overestimate long or
diagonal objects), `none` = point.

## Certainty levels

| certainty | meaning |
|---|---|
| `confirmed` | existence, identity and activity confirmed by a cited public source (`source_url`) |
| `osm_tagged` | only an OSM tag; may be outdated or mis-tagged. Notes may add a visual check |

## Manual decisions — `data/pilot/consumers_manual.csv`

Columns: `action,consumer_id,name,category,latitude,longitude,certainty,source_url,notes`

- `remove` — drop an OSM candidate (reason required in `notes`);
- `update` — change name / category / certainty / notes of an existing candidate
  (empty cells keep the OSM value; `confirmed` requires `source_url`);
- `add` — add a consumer missing from OSM (name, category, certainty, `source_url`
  and Romanian coordinates required).

Decisions are keyed by OSM id, so they survive re-running the OSM download.
If an id disappears (OSM edit or a different duplicate kept), `build_consumers.py`
stops with a clear error naming the row.

## Result (2026-11-19)

56 consumers within 10 km of at least one pilot facility: 16 hospitals, 11 industrial,
9 greenhouses, 9 swimming pools, 5 district-heating substations, 3 wastewater
plants, 3 silo sites. **8 confirmed**, 48 `osm_tagged`.

Confirmed: SJU Ploiești (main site, Boldescu, Pneumologie), Ploiești WWTP (new plant
due Dec 2027), UZTEL, BAT, Unilever, Hotel Plaisir indoor pool.
Removed: UPU duplicate, ambulance station, UPETROM 1 Mai (bankrupt).

Findings from visual checks (Google satellite, 2026-11-19):
- no large commercial greenhouse complex near the pilot sites — only small production
  greenhouses (500–800 m² each) and garden tunnels;
- the three silo sites are real grain/food sites (one active base 1.5 km from
  Petrobrazi), but on-site drying is not publicly confirmed;
- Isover (Saint-Gobain mineral wool, near Petrotel) is a **heat source** (furnaces),
  not a consumer — not included here; candidate for the facility list if public data allows.

## Limitations

1. OSM coverage is incomplete and not always current; absence from OSM ≠ absence on the ground.
2. `confirmed` means the site exists and is active, not that it is connected to, or
   willing to buy, recovered heat.
3. No heat-demand figures: none are public for these sites.
4. District-heating network (SACET) is confirmed by public sources; individual
   substation locations come from OSM only.
5. `HeatConsumer` (backend) has no `certainty` / `source_url` / `notes` fields: they are
   present in `consumers.json` and ignored by the backend until the contract is extended
   (to be agreed with Backend and Frontend).