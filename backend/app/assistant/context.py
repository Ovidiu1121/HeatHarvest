"""Turn the identifiers the frontend sends into FACTS read from the existing services.

The frontend never supplies measured values. Every number here comes from the same functions that serve
the HeatHarvest API, so the assistant cannot disagree with what the page shows.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from app.assistant.models import AssistantContext
from app.services.scenario import simulate_energy_scenario

logger = logging.getLogger(__name__)

ValueClass = Literal["observed", "satellite_derived", "reported", "modeled", "assumption", "missing", "profile"]
PAGE_NAMES = {"explore": "Explore", "analysis": "Opportunity Analysis", "compare": "Compare & Audit"}
# Legacy summary fields carry the same RH-10 indicators as the evidence records.
LEGACY_METRICS = {"mean_anomaly_c": "mean_p99_lst_contrast", "anomaly_frequency": "p99_lst_contrast_frequency"}


@dataclass
class Fact:
    id: str
    label: str
    value: Any
    unit: str | None = None
    value_class: ValueClass = "profile"
    source: str | None = None
    source_url: str | None = None
    note: str | None = None

    def as_prompt(self) -> dict[str, Any]:
        data = {"id": self.id, "label": self.label, "value": self.value, "class": self.value_class}
        for key in ("unit", "source", "note"):
            if getattr(self, key):
                data[key] = getattr(self, key)
        return data


@dataclass
class AssistantData:
    """Read-only access to the services behind the existing endpoints (injected by app.main)."""

    facility: Callable[[str], Any]            # FacilityResponse, raises on unknown id
    facility_ids: Callable[[], list[str]]
    evidence: Callable[[str], Any]            # EvidenceResponse
    comparison: Callable[[], Any]             # ComparisonResult
    development_sites: Callable[[], Any]      # DevelopmentSiteCollection (all statuses, no facility filter)
    consumers: Callable[[], list[Any]]        # HeatConsumer records of the published inventory
    heat_sources: Callable[[float, float], Any]  # HeatSourceSearchResult


@dataclass
class ResolvedContext:
    facts: list[Fact] = field(default_factory=list)
    label: str = ""
    problems: list[str] = field(default_factory=list)


def _number(value: Any, digits: int | None = None) -> Any:
    if isinstance(value, float) and digits is not None:
        return round(value, digits)
    return value


def _missing(fact_id: str, label: str, reason: str, unit: str | None = None, source: str | None = None) -> Fact:
    return Fact(fact_id, label, None, unit, "missing", source, note=reason)


def _facility_facts(data: AssistantData, facility_id: str, out: ResolvedContext, full: bool) -> str | None:
    try:
        facility = data.facility(facility_id)
    except Exception:  # noqa: BLE001 - an unknown or unreadable facility is reported, not raised.
        out.problems.append(f"Facility {facility_id} could not be loaded.")
        return None
    f = facility_id
    out.facts.append(Fact(f"{f}.name", "Facility", facility.name, source="HeatHarvest facility catalog"))
    if facility.operator:
        out.facts.append(Fact(f"{f}.operator", "Operator", facility.operator, source="HeatHarvest facility catalog"))
    if facility.industrial_sector:
        out.facts.append(Fact(f"{f}.sector", "Industrial sector", facility.industrial_sector))

    analysis = facility.satellite_analysis
    landsat = "Landsat (USGS Collection 2 surface temperature), RH-10 method"
    if analysis.valid_observations:
        out.facts.append(Fact(f"{f}.analysis_period", "Landsat analysis period",
                              f"{analysis.start_date} to {analysis.end_date}", None, "satellite_derived", landsat,
                              note="Historical observations, not live measurements."))
        out.facts.append(Fact(f"{f}.valid_observations", "Valid Landsat observations", analysis.valid_observations,
                              "scenes", "satellite_derived", landsat))
        for legacy, metric in LEGACY_METRICS.items():
            value = getattr(analysis, legacy)
            label = ("Mean p99 surface temperature contrast" if metric == "mean_p99_lst_contrast"
                     else "Share of scenes with p99 contrast at or above 1.0 °C")
            unit = "°C" if metric == "mean_p99_lst_contrast" else "fraction"
            if value is None:
                out.facts.append(_missing(f"{f}.{metric}", label, "Not published for this facility.", unit, landsat))
            else:
                out.facts.append(Fact(f"{f}.{metric}", label, _number(value, 3), unit, "satellite_derived", landsat))
        out.facts.append(Fact(f"{f}.data_confidence", "Landsat data confidence", analysis.data_confidence,
                              None, "satellite_derived", landsat))
        if full and analysis.quality_notes:
            out.facts.append(Fact(f"{f}.quality_notes", "Landsat quality notes", analysis.quality_notes[:8],
                                  None, "satellite_derived", landsat))
    else:
        out.facts.append(_missing(f"{f}.landsat", "Landsat thermal analysis",
                                  "No published Landsat thermal analysis for this facility.", source=landsat))

    if full:
        _evidence_facts(data, f, out)

    reported = facility.public_industrial_data
    for key, label in (("reported_electricity_mwh_per_year", "Reported electricity output"),
                       ("reported_heat_mwh_per_year", "Reported heat output")):
        value = getattr(reported, key)
        if value is None:
            out.facts.append(_missing(f"{f}.{key}", label, "No reported figure in the facility record.", "MWh/year"))
        else:
            year = f" ({reported.report_year})" if reported.report_year else ""
            out.facts.append(Fact(f"{f}.{key}", label + year, value, "MWh/year", "reported",
                                  "Public industrial report", reported.source_url))

    ranking = facility.ranking
    method = "Geographic priority: 100 × max(0, 1 − distance_km / 10) to the nearest identified consumer"
    if ranking.opportunity_score is None:
        out.facts.append(_missing(f"{f}.opportunity_score", "Opportunity score",
                                  "Not computed (no valid consumer match or coordinates).", "0–100", method))
    else:
        out.facts.append(Fact(f"{f}.opportunity_score", "Opportunity score (preliminary geographic priority)",
                              _number(ranking.opportunity_score, 1), "0–100", "modeled", method))
    if ranking.confidence_score is None:
        out.facts.append(_missing(f"{f}.confidence_score", "Confidence score",
                                  "Inventory coverage is not quantified, so no confidence score exists.", "0–100"))
    else:
        out.facts.append(Fact(f"{f}.confidence_score", "Confidence score (inventory coverage)",
                              _number(ranking.confidence_score, 1), "0–100", "modeled"))
    if ranking.reasons:
        out.facts.append(Fact(f"{f}.ranking_reasons", "Ranking reasons", ranking.reasons, value_class="modeled"))
    out.facts.append(Fact(f"{f}.consumer_inventory_status", "Consumer inventory status",
                          facility.consumer_inventory_status, value_class="profile",
                          note="'incomplete' means coverage is partial and matches are provisional."))
    out.facts.append(Fact(f"{f}.nearby_consumer_count", "Identified potential consumers within 10 km",
                          len(facility.nearby_consumers), "consumers", "observed",
                          "RH-11 published pilot inventory"))
    return facility.name


def _evidence_facts(data: AssistantData, f: str, out: ResolvedContext) -> None:
    try:
        evidence = data.evidence(f)
    except Exception:  # noqa: BLE001
        out.facts.append(_missing(f"{f}.evidence", "Evidence by source", "Evidence could not be loaded."))
        return
    for source in evidence.sources:
        sid = source.source_id
        out.facts.append(Fact(f"{f}.{sid}.availability", f"{sid.upper()} evidence availability", source.availability,
                              value_class="missing" if source.availability in ("missing", "unavailable") else "profile",
                              note=source.reason))
        for record in [r for r in source.records if r.level == "summary"][:6]:
            if f"{f}.{record.indicator}" in {fact.id for fact in out.facts}:
                continue
            time = record.time
            period = f"{time.start_date} to {time.end_date}" if time and time.start_date else None
            if record.availability != "available":
                out.facts.append(_missing(f"{f}.{sid}.{record.indicator}", record.indicator,
                                          record.reason or record.availability, record.unit, record.source.name))
                continue
            note = ", ".join(filter(None, [
                f"period {period}" if period else None,
                f"{record.valid_observation_count} observations" if record.valid_observation_count is not None else None,
            ])) or None
            out.facts.append(Fact(f"{f}.{sid}.{record.indicator}", record.indicator, _number(record.value, 3),
                                  record.unit, record.value_class or "satellite_derived", record.source.name,
                                  record.source.url, note))


def _consumer_facts(data: AssistantData, consumer_id: str, out: ResolvedContext) -> str | None:
    try:
        consumer = next((c for c in data.consumers() if c.consumer_id == consumer_id), None)
    except Exception:  # noqa: BLE001
        consumer = None
    if consumer is None:
        out.problems.append(f"Consumer {consumer_id} is not in the published inventory.")
        return None
    c = f"consumer.{consumer_id}"
    certainty = {"confirmed": "Site verified by a public source", "osm_tagged": "OpenStreetMap-tagged candidate"}
    out.facts += [
        Fact(f"{c}.name", "Consumer", consumer.name, source="RH-11 published pilot inventory"),
        Fact(f"{c}.category", "Consumer category", consumer.category, value_class="observed"),
        Fact(f"{c}.certainty", "Verification", certainty.get(consumer.certainty or "", "Unknown"),
             value_class="observed", source_url=consumer.source_url),
    ]
    if consumer.notes:
        out.facts.append(Fact(f"{c}.notes", "Inventory notes", consumer.notes[:400], value_class="observed"))
    lat, lon = consumer.coordinates.latitude, consumer.coordinates.longitude
    if lat is not None and lon is not None:
        _heat_source_facts(data, lat, lon, c, out)
    return consumer.name


def _heat_source_facts(data: AssistantData, lat: float, lon: float, prefix: str, out: ResolvedContext) -> None:
    try:
        result = data.heat_sources(lat, lon)
    except Exception:  # noqa: BLE001
        return
    sources = [{"facility_id": s.facility_id, "name": s.name, "distance_km": round(s.distance_km, 2)}
               for s in result.heat_sources[:5]]
    out.facts.append(Fact(f"{prefix}.heat_sources", "Industrial facilities within the search radius (straight line)",
                          sources, "km", "observed", "Haversine distance to facility reference points"))


def _site_facts(data: AssistantData, site_id: str, out: ResolvedContext) -> str | None:
    try:
        collection = data.development_sites()
    except Exception:  # noqa: BLE001
        out.problems.append("Development site data is unavailable.")
        return None
    feature = next((ft for ft in collection.features if ft.properties.candidate_id == site_id), None)
    if feature is None:
        out.problems.append(f"Development site {site_id} is not in the published screening.")
        return None
    p = feature.properties
    s = f"site.{site_id}"
    source = "RH-39 preliminary land screening"
    props = p.model_dump(mode="json")
    screening = {k: v for k, v in (props.get("screening") or {}).items()
                 if isinstance(v, str) or k in ("road_distance_m", "mean_slope_deg")}
    out.facts += [
        Fact(f"{s}.land_use", "Land use (OSM)", p.land_use, value_class="observed", source=source),
        Fact(f"{s}.area_ha", "Area", _number(p.area_ha, 2), "ha", "observed", source),
        Fact(f"{s}.status", "Screening status", p.status, value_class="modeled", source=source,
             note="Preliminary geographic screening, not legal, engineering or flood clearance."),
        Fact(f"{s}.tier", "Final preliminary tier", props.get("final_preliminary_tier"), value_class="modeled", source=source),
        Fact(f"{s}.screening", "Screening results", screening, value_class="modeled", source=source),
        Fact(f"{s}.visual_review", "Visual review status", props.get("visual_review_status"), value_class="observed"),
        Fact(f"{s}.clearance", "Clearance status", props.get("final_clearance_status"), value_class="modeled"),
    ]
    if props.get("review_reasons"):
        out.facts.append(Fact(f"{s}.review_reasons", "Review reasons", props["review_reasons"], value_class="modeled"))
    associations = [{"facility_id": a["facility_id"], "distance_km": round(a["distance_km"], 2)}
                    for a in (props.get("associations") or [])][:6]
    out.facts.append(Fact(f"{s}.associations", "Facilities within 10 km (minimum footprint distance)",
                          associations, "km", "observed", source))
    attribution = getattr(collection, "attribution", None) or []
    if attribution:
        names = [a.name for a in attribution]
        out.facts.append(Fact("sites.attribution", "Screening data sources", names[:6], value_class="profile"))
    return f"{p.land_use} · {p.area_ha:.1f} ha"


def _comparison_facts(data: AssistantData, ids: list[str], out: ResolvedContext) -> None:
    try:
        comparison = data.comparison().model_dump(mode="json")
    except Exception:  # noqa: BLE001
        out.problems.append("Comparison data is unavailable.")
        return
    for row in comparison.get("facilities", []):
        if ids and row.get("facility_id") not in ids:
            continue
        ranking = row.get("ranking") or {}
        consumers = row.get("consumers") or {}
        sites = row.get("development_sites") or {}
        thermal = row.get("thermal") or {}
        summary = {
            "name": row.get("name"),
            "opportunity_score": None if ranking.get("opportunity_score") is None else round(ranking["opportunity_score"], 1),
            "confidence_score": ranking.get("confidence_score"),
            "consumers_total": consumers.get("total"),
            "consumers_verified": consumers.get("verified"),
            "nearest_consumer_km": None if consumers.get("nearest_distance_km") is None else round(consumers["nearest_distance_km"], 2),
            "priority_sites": sites.get("priority"),
            "review_sites": sites.get("review"),
            "landsat_published": thermal.get("published"),
            "landsat_observations": thermal.get("valid_observations"),
            "landsat_confidence": thermal.get("data_confidence"),
            "evidence_sources": {s["source_id"]: s["availability"] for s in row.get("evidence_sources") or []},
            "data_gaps": row.get("data_gaps") or [],
        }
        out.facts.append(Fact(f"compare.{row.get('facility_id')}", f"Comparison row: {row.get('name')}", summary,
                              value_class="modeled", source="GET /comparison",
                              note="Values are null when missing; null is not zero."))


def _scenario_facts(context: AssistantContext, out: ResolvedContext) -> None:
    inputs = context.scenario_inputs
    if inputs is None:
        return
    try:
        result = simulate_energy_scenario(inputs)
    except (OverflowError, ValueError):
        out.problems.append("The scenario inputs are outside the supported range.")
        return
    out.facts += [
        Fact("scenario.thermal_power_mw", "Assumed thermal power (your input)", inputs.thermal_power_mw, "MW", "assumption"),
        Fact("scenario.hours_per_year", "Operating hours (your input)", inputs.hours_per_year, "hours/year", "assumption"),
        Fact("scenario.delivered_fraction", "Delivered fraction (your input)", inputs.delivered_fraction, "fraction", "assumption"),
        Fact("scenario.estimated_delivered_mwh_year", "Estimated delivered energy", result.estimated_delivered_mwh_year,
             "MWh/year", "modeled", "power × hours × delivered fraction",
             note="Computed only from your assumptions; not a measured or recoverable-heat estimate."),
    ]
    if inputs.price_eur_per_mwh is None:
        out.facts.append(_missing("scenario.gross_value", "Indicative gross energy value", "No price was entered.", "EUR/year"))
    else:
        out.facts += [
            Fact("scenario.price_eur_per_mwh", "Energy price (your input)", inputs.price_eur_per_mwh, "EUR/MWh", "assumption"),
            Fact("scenario.gross_value", "Indicative gross energy value", result.indicative_gross_energy_value_eur_year,
                 "EUR/year", "modeled", "estimated energy × price",
                 note="Gross value before any costs; not profit, savings or ROI."),
        ]


def resolve_context(context: AssistantContext, data: AssistantData) -> ResolvedContext:
    out = ResolvedContext()
    parts = [PAGE_NAMES[context.page]]
    selection = context.selection
    facility_id = context.facility_id or (selection.facility_id if selection else None)
    if facility_id:
        name = _facility_facts(data, facility_id, out, full=context.page != "compare")
        if name:
            parts.append(name)
    if context.page == "explore" and context.consumer_id:
        name = _consumer_facts(data, context.consumer_id, out)
        if name:
            parts.append(name)
    if context.page == "explore" and context.site_id:
        name = _site_facts(data, context.site_id, out)
        if name:
            parts.append(f"Site {name}")
    if context.page == "explore" and context.point and not context.consumer_id:
        _heat_source_facts(data, context.point[0], context.point[1], "point", out)
        parts.append("Map point")
    if context.page == "compare" or len(context.compare_ids) > 1:
        _comparison_facts(data, list(context.compare_ids), out)
    if context.filters:
        radius = context.filters.consumer_radius_km
        if radius:
            out.facts.append(Fact("filters.consumer_radius_km", "Consumer search radius on the map", radius, "km", "assumption"))
    _scenario_facts(context, out)
    metric = context.metric_id or (selection.metric_id if selection else None)
    if metric:
        parts.append(metric.replace("_", " "))
    out.label = " · ".join(parts)
    return out
