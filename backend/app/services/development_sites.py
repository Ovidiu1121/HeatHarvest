import csv
import json
import math
import re
from collections.abc import Collection
from datetime import date
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from app.models.development_site import (
    DevelopmentSiteAssociation,
    DevelopmentSiteAttribution,
    DevelopmentSiteCollection,
    DevelopmentSiteCounts,
    DevelopmentSiteCurrentReview,
    DevelopmentSiteFeature,
    DevelopmentSiteHistoricalReview,
    DevelopmentSiteMultiPolygon,
    DevelopmentSitePolygon,
    DevelopmentSiteProperties,
    DevelopmentSiteScreening,
    DevelopmentSiteStatus,
)


LAND_SCREENING_DIR = Path(__file__).resolve().parents[3] / "data/pilot/land_screening"
MAX_SITE_RADIUS_KM = 10
GEOMETRY = TypeAdapter(DevelopmentSitePolygon | DevelopmentSiteMultiPolygon)
SITE_STATUS = {
    "priority_recent_visual_review": "priority",
    "priority_historical_reference_only": "priority",
    "infrastructure_review_required": "review",
    "hydrography_review_required": "review",
    "visual_additional_review_required": "review",
    "visual_review_pending": "review",
}
NOTES = [
    "Preliminary geographic opportunities in the analysed Ploiești–Brazi pilot area. "
    "Land availability, buildability, heat supply or demand, pipeline routes and economics require separate assessment.",
    "Distances use RH-39 minimum polygon-to-facility-footprint measurements in UTM 35N. "
    "Associations cover the saved pilot extent and footprint approximations.",
    "Flood screening and approximate visual comparison do not provide flood clearance. "
    "Raster NoData leaves flood conditions unknown.",
    "Mapped road proximity does not establish access. Electrical infrastructure screening is not automated.",
    "Historical references reflect earlier observations. Recent visual evidence and automated screening are shown separately.",
]
ATTRIBUTION = [
    DevelopmentSiteAttribution(name=name, url=url) for name, url in (
        ("OpenStreetMap contributors (ODbL 1.0)", "https://www.openstreetmap.org/copyright"),
        ("Geofabrik Romania extracts", "https://download.geofabrik.de/europe/romania.html"),
        ("ESA WorldCover 2021 v200 (CC BY 4.0)", "https://worldcover2021.esa.int/"),
        ("Dynamic World, Google and WRI, modified Copernicus Sentinel data (2026), CC BY 4.0",
         "https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1"),
        ("Copernicus DEM GLO-30 (surface model)", "https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model"),
        ("Romanian Ministry of Environment protected areas", "https://mmediu.ro/portal-gis/date-spatiale/arii-naturale-protejate-de-interes-national-si-international/"),
        ("JRC / Copernicus EMS EFAS v3.1.1 (ODbL 1.0, © European Union 1995–2026)", "https://doi.org/10.2905/JRC.WPE5YRR"),
        ("Copernicus Browser Sentinel-2 L2A", "https://browser.dataspace.copernicus.eu/"),
        ("ANAR cycle 2 visual reference", "https://harticiclul2.inundatii.ro/"),
    )
]


class DevelopmentSiteDataUnavailable(Exception):
    """No usable publication is available for the requested site scope."""


class DevelopmentSiteRadiusUnavailable(Exception):
    """The requested radius exceeds the association extent of this publication."""


def _identifier(value: object) -> str | None:
    if isinstance(value, str) and value.strip() and len(value) <= 100:
        return value
    return None


def _code(value: object) -> str | None:
    # Only expose published status codes. Free-text review notes and attachment paths stay in the source files.
    if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,159}", value):
        return value
    return None


def _number(value: object, maximum: float = math.inf) -> float | None:
    if type(value) in (int, float) and 0 <= value <= maximum:
        try:
            parsed = float(value)
        except OverflowError:
            return None
        return parsed if math.isfinite(parsed) else None
    return None


def _boolean(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _date(value: object) -> date | None:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def _screening(p: dict) -> DevelopmentSiteScreening:
    years = p.get("flood_return_period_years")
    return DevelopmentSiteScreening(
        worldcover_status=_code(p.get("wc_screening_status")),
        dynamic_world_status=_code(p.get("dw_screening_status")),
        road_status=_code(p.get("road_screening_status")),
        road_access_status=_code(p.get("road_access_status")),
        terrain_status=_code(p.get("terrain_status")),
        flood_status=_code(p.get("flood_screening_status")),
        flood_hazard_status=_code(p.get("flood_hazard_status")),
        infrastructure_status=_code(p.get("infrastructure_status")),
        hydrography_status=_code(p.get("hydro_screening_status")),
        worldcover_crop_pct=_number(p.get("wc_crop_pct"), 100),
        worldcover_grass_pct=_number(p.get("wc_grass_pct"), 100),
        worldcover_bare_pct=_number(p.get("wc_bare_pct"), 100),
        area_at_or_below_5_deg_pct=_number(p.get("slope_le_5_pct"), 100),
        flood_nodata_pct=_number(p.get("flood_nodata_pct"), 100),
        road_distance_m=_number(p.get("eligible_road_distance_m")),
        mean_slope_deg=_number(p.get("slope_deg_mean"), 90),
        protected_areas_passed=_boolean(p.get("protected_area_screening_pass")),
        protected_area_overlap_ha=_number(p.get("protected_area_overlap_ha")),
        flood_return_period_years=years if type(years) is int and years >= 0 else None,
        electrical_network="not_evaluated" if p.get("electrical_network_automated_screening") == "not_evaluated" else None,
    )


def _current_review(p: object) -> DevelopmentSiteCurrentReview | None:
    if not isinstance(p, dict) or not p:
        return None
    return DevelopmentSiteCurrentReview(
        review_date=_date(p.get("review_date")),
        sentinel2_status=_code(p.get("sentinel2_review")),
        anar_f100_status=_code(p.get("anar_f100_review_as_recorded")),
        anar_f100_layer_confirmation=_code(p.get("anar_f100_layer_confirmation")),
        anar_exact_polygon_overlay=_boolean(p.get("anar_exact_polygon_overlay")),
        anar_model_coverage_confirmed=_boolean(p.get("anar_model_coverage_confirmed")),
    )


def _historical_review(p: object) -> DevelopmentSiteHistoricalReview | None:
    if not isinstance(p, dict) or not p:
        return None
    return DevelopmentSiteHistoricalReview(
        review_date=_date(p.get("historical_review_date")),
        sentinel2_status=_code(p.get("historical_sentinel2_review")),
        anar_f100_status=_code(p.get("historical_anar_f100_review")),
        geometry_iou_pct=_number(p.get("geometry_iou_pct"), 100),
    )


def _review_reasons(properties: dict, tier: str) -> list[str]:
    reasons = [tier] if SITE_STATUS[tier] == "review" else []
    for field in ("infrastructure_review_flags", "hydro_review_flags", "road_terrain_review_flags", "dw_review_flags"):
        flags = properties.get(field)
        if isinstance(flags, list):
            reasons.extend(code for flag in flags if (code := _code(flag)) is not None)
    if tier == "visual_additional_review_required":
        evidence = properties.get("current_visual_review_evidence")
        notes = evidence.get("notes") if isinstance(evidence, dict) else None
        if isinstance(notes, str):
            # Use only reasons explicitly listed in the written classification.
            classification = notes.lower().partition("manual classification:")[2].replace("-", " ")
            for phrase, code in (
                ("electrical infrastructure", "possible_electrical_infrastructure"),
                ("access track", "possible_access_track"),
                ("apsfr proximity", "apsfr_proximity_for_visual_review"),
            ):
                if phrase in classification:
                    reasons.append(code)
    return list(dict.fromkeys(reasons))


def _final_collection() -> dict:
    try:
        path = LAND_SCREENING_DIR / "osm_land_final_results.geojson"
        collection = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise DevelopmentSiteDataUnavailable("Development site data is unavailable.") from exc
    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection" or not isinstance(collection.get("features"), list):
        raise DevelopmentSiteDataUnavailable("Development site data is unavailable.")
    return collection


def _published_radius(collection: dict) -> float | None:
    metadata = collection.get("facility_association")
    if not isinstance(metadata, dict):
        return None
    metres = _number(metadata.get("radius_m"), MAX_SITE_RADIUS_KM * 1000)
    return metres / 1000 if metres else None


def _screened_facility_ids() -> set[str]:
    unavailable = "RH-39 screening coverage is unavailable."
    try:
        path = LAND_SCREENING_DIR / "combined_search_area.geojson"
        coverage = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise DevelopmentSiteDataUnavailable(unavailable) from exc
    if not isinstance(coverage, dict) or coverage.get("type") != "FeatureCollection":
        raise DevelopmentSiteDataUnavailable(unavailable)
    features = coverage.get("features")
    if not isinstance(features, list) or len(features) != 1 or not isinstance(features[0], dict):
        raise DevelopmentSiteDataUnavailable(unavailable)
    properties = features[0].get("properties")
    ids = properties.get("facility_ids") if isinstance(properties, dict) else None
    if not isinstance(ids, list) or not ids or any(_identifier(value) is None for value in ids):
        raise DevelopmentSiteDataUnavailable(unavailable)
    screened_ids = set(ids)
    if len(screened_ids) != len(ids) or properties.get("facility_count") != len(ids):
        raise DevelopmentSiteDataUnavailable(unavailable)
    return screened_ids


def _read_pairs(radius_km: float) -> tuple[dict[str, dict[str, float]], bool]:
    pairs: dict[str, dict[str, float]] = {}
    duplicate_keys: set[tuple[str, str]] = set()
    partial = False
    try:
        path = LAND_SCREENING_DIR / "osm_land_facility_pairs.csv"
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if not {"candidate_id", "facility_id", "distance_to_perimeter_m"}.issubset(reader.fieldnames or []):
                raise ValueError("Missing association columns")
            for row in reader:
                candidate_id = _identifier(row.get("candidate_id"))
                facility_id = _identifier(row.get("facility_id"))
                try:
                    distance = float(row["distance_to_perimeter_m"]) / 1000
                except (TypeError, ValueError):
                    distance = math.nan
                if not candidate_id or not facility_id or not 0 <= distance <= radius_km:
                    partial = True
                    continue
                links = pairs.setdefault(candidate_id, {})
                key = (candidate_id, facility_id)
                if facility_id in links or key in duplicate_keys:
                    links.pop(facility_id, None)
                    duplicate_keys.add(key)
                    partial = True
                else:
                    links[facility_id] = distance
    except (OSError, ValueError, csv.Error) as exc:
        raise DevelopmentSiteDataUnavailable("Development site associations are unavailable.") from exc
    return pairs, partial


def _associations(raw_links: object, pairs: dict[str, float], radius_km: float) -> tuple[list[DevelopmentSiteAssociation] | None, bool]:
    if not isinstance(raw_links, list):
        return None, True
    embedded = {}
    for link in raw_links:
        if not isinstance(link, dict):
            return None, True
        facility_id = _identifier(link.get("facility_id"))
        metres = _number(link.get("distance_to_perimeter_m"), radius_km * 1000)
        if not facility_id or metres is None or facility_id in embedded:
            return None, True
        embedded[facility_id] = metres / 1000
    matches = [
        DevelopmentSiteAssociation(facility_id=facility_id, distance_km=distance)
        for facility_id, distance in sorted(pairs.items(), key=lambda pair: (pair[1], pair[0]))
        if embedded.get(facility_id) == distance
    ]
    inconsistent = embedded != pairs
    return (matches if matches or not inconsistent else None), inconsistent


def search_development_sites(
    *,
    facility_id: str | None,
    radius_km: float | None,
    statuses: Collection[DevelopmentSiteStatus],
    min_area_ha: float | None,
    max_area_ha: float | None,
) -> DevelopmentSiteCollection:
    """Apply query filters to the saved, classified pilot snapshot."""
    if facility_id is not None and facility_id not in _screened_facility_ids():
        raise DevelopmentSiteDataUnavailable("RH-39 screening is unavailable for this facility.")
    collection = _final_collection()
    published_radius = _published_radius(collection)
    radius = (radius_km if radius_km is not None else published_radius) if facility_id else None
    if radius is not None and published_radius is not None and radius > published_radius:
        raise DevelopmentSiteRadiusUnavailable("The search radius exceeds the published association extent.")

    pairs = None
    partial_pairs = True
    if published_radius is not None:
        try:
            pairs, partial_pairs = _read_pairs(published_radius)
        except DevelopmentSiteDataUnavailable:
            if facility_id:
                raise
    if facility_id and pairs is None:
        raise DevelopmentSiteDataUnavailable("Development site associations are unavailable.")

    sites: dict[str, DevelopmentSiteFeature] = {}
    seen: set[str] = set()
    partial_sites = False
    for raw in collection["features"]:
        p = raw.get("properties") if isinstance(raw, dict) else None
        if not isinstance(p, dict) or raw.get("type") != "Feature":
            partial_sites = True
            continue
        candidate_id = _identifier(p.get("candidate_id"))
        if not candidate_id or candidate_id in seen:
            if candidate_id:
                sites.pop(candidate_id, None)
            partial_sites = True
            continue
        seen.add(candidate_id)
        tier = _code(p.get("final_preliminary_tier"))
        if tier == "not_evaluated_infrastructure":
            continue
        if tier not in SITE_STATUS:
            partial_sites = True
            continue
        status = SITE_STATUS[tier]
        if "final_preliminary_priority" in p and p["final_preliminary_priority"] is not (status == "priority"):
            partial_sites = True
            continue
        try:
            geometry = GEOMETRY.validate_json(json.dumps(raw.get("geometry")), strict=True)
        except ValidationError:
            partial_sites = True
            continue
        links = None
        if pairs is not None and published_radius is not None:
            links, inconsistent = _associations(p.get("associated_facilities"), pairs.get(candidate_id, {}), published_radius)
            partial_pairs |= inconsistent
        clearance = "not_assessed_no_legal_engineering_or_flood_clearance"
        sites[candidate_id] = DevelopmentSiteFeature(
            type="Feature",
            geometry=geometry,
            properties=DevelopmentSiteProperties(
                candidate_id=candidate_id,
                area_ha=_number(p.get("area_ha")),
                land_use=_code(p.get("landuse")),
                status=status,
                final_preliminary_tier=tier,
                screening=_screening(p),
                visual_review_status=_code(p.get("manual_review_current_status")),
                current_visual_review=_current_review(p.get("current_visual_review_evidence")),
                historical_review=_historical_review(p.get("historical_review_reference")),
                review_reasons=_review_reasons(p, tier),
                associations=links,
                final_clearance_status=clearance if p.get("final_clearance_status") == clearance else None,
            ),
        )

    if partial_sites and not sites:
        raise DevelopmentSiteDataUnavailable("Development site data is unavailable.")
    if facility_id and sites and all(site.properties.associations is None for site in sites.values()):
        raise DevelopmentSiteDataUnavailable("Development site associations are unavailable.")
    partial_pairs |= pairs is not None and not pairs.keys() <= seen
    counts = DevelopmentSiteCounts(priority=0, review=0)
    features = []
    for candidate_id in sorted(sites):
        site = sites[candidate_id]
        properties = site.properties
        area = properties.area_ha
        if min_area_ha is not None and (area is None or area < min_area_ha):
            continue
        if max_area_ha is not None and (area is None or area > max_area_ha):
            continue
        if radius is not None and not any(
            pair.facility_id == facility_id and pair.distance_km <= radius for pair in properties.associations or []
        ):
            continue
        if properties.status == "priority":
            counts.priority += 1
        else:
            counts.review += 1
        if properties.status in statuses:
            features.append(site)

    notes = list(NOTES)
    if partial_sites:
        notes.append("Some candidate records could not be read.")
    if partial_pairs:
        notes.append("Some published facility associations are unavailable. Results may be incomplete.")
    return DevelopmentSiteCollection(
        type="FeatureCollection",
        facility_id=facility_id,
        radius_km=radius,
        max_association_radius_km=published_radius,
        data_status="partial" if partial_sites or partial_pairs else "available",
        counts=counts,
        distance_method="minimum_polygon_to_facility_footprint",
        features=features,
        notes=notes,
        attribution=ATTRIBUTION,
    )
