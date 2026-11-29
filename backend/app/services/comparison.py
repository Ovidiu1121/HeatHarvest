from collections import Counter

from app.models.comparison import (
    ComparisonResult,
    ConsumerSummary,
    DevelopmentSiteSummary,
    EvidenceSourceStatus,
    FacilityComparison,
    ThermalSummary,
)
from app.models.consumer_search import FilterOption
from app.models.facility import Facility
from app.services.development_sites import DevelopmentSiteDataUnavailable, search_development_sites
from app.services.evidence import get_facility_evidence
from app.services.ranking import RADIUS_KM, ConsumerInventory, match_consumers


SOURCE_NAMES = {"landsat": "Landsat", "ecostress": "ECOSTRESS"}
NOTES = [
    "Indicators are shown side by side. They are not combined into a new score or ranking.",
    "The geographic priority is the existing RH-17 indicator based on the nearest consumer within "
    f"{RADIUS_KM:g} km; it does not use satellite evidence.",
    "Verified consumers have a site location confirmed by a public source; this does not confirm heat demand.",
    "Development sites are preliminary geographic opportunities, not confirmed available or buildable land.",
    "Satellite surface temperature anomalies are not a measure of recoverable heat.",
    "Distances are straight-line estimates, not pipeline routes.",
]


def _consumers(facility: Facility, inventory: ConsumerInventory | None):
    matching = match_consumers(facility.coordinates, inventory)
    consumers = matching.nearby_consumers
    summary = ConsumerSummary(
        total=len(consumers),
        nearest_distance_km=consumers[0].distance_km if consumers else None,
        verified=sum(consumer.certainty == "confirmed" for consumer in consumers),
        by_category=[
            FilterOption(value=category, count=count)
            for category, count in sorted(Counter(consumer.category for consumer in consumers).items())
        ],
    )
    return matching, summary


def _development_sites(facility_id: str) -> DevelopmentSiteSummary:
    try:
        sites = search_development_sites(
            facility_id=facility_id, radius_km=None, statuses={"priority", "review"},
            min_area_ha=None, max_area_ha=None,
        )
    except DevelopmentSiteDataUnavailable as exc:
        return DevelopmentSiteSummary(availability="unavailable", reason=str(exc))
    return DevelopmentSiteSummary(
        availability=sites.data_status,
        radius_km=sites.radius_km,
        priority=sites.counts.priority,
        review=sites.counts.review,
    )


def _data_gaps(facility: Facility, comparison: FacilityComparison) -> list[str]:
    gaps = []
    if facility.coordinates.latitude is None or facility.coordinates.longitude is None:
        gaps.append("Facility coordinates are missing.")
    if comparison.consumer_inventory_status == "unavailable":
        gaps.append("The consumer inventory is unavailable.")
    elif comparison.consumer_inventory_status == "incomplete":
        gaps.append("The consumer inventory is incomplete, so consumer counts may be too low.")
    if comparison.ranking.opportunity_score is None:
        gaps.append("No geographic priority is available.")
    if comparison.ranking.confidence_score is None:
        gaps.append("No inventory confidence score is available.")
    industrial = facility.public_industrial_data
    if industrial.reported_electricity_mwh_per_year is None and industrial.reported_heat_mwh_per_year is None:
        gaps.append("No reported energy figures in the public data used by the pilot.")
    if not comparison.thermal.published:
        gaps.append("No published satellite observations.")
    if comparison.development_sites.availability == "unavailable":
        gaps.append("Development site data is unavailable.")
    elif comparison.development_sites.availability == "partial":
        gaps.append("Development site data is partial; counts may be incomplete.")
    for source in comparison.evidence_sources:
        if source.availability != "complete":
            name = SOURCE_NAMES.get(source.source_id, source.source_id)
            detail = (source.reason or f"evidence is {source.availability}").rstrip(".")
            gaps.append(f"{name}: {detail}.")
    return gaps


def compare_facilities(facilities: list[Facility], inventory: ConsumerInventory | None) -> ComparisonResult:
    """One row of existing indicators per facility, without combining them into a new ranking."""
    rows = []
    for facility in facilities:
        matching, consumers = _consumers(facility, inventory)
        analysis = facility.satellite_analysis
        evidence = get_facility_evidence(facility)
        row = FacilityComparison(
            facility_id=facility.facility_id,
            name=facility.name,
            industrial_sector=facility.industrial_sector,
            operator=facility.operator,
            coordinates=facility.coordinates,
            ranking=matching.ranking,
            consumer_inventory_status=matching.inventory_status,
            consumers=consumers,
            development_sites=_development_sites(facility.facility_id),
            thermal=ThermalSummary(
                published=analysis.valid_observations > 0,
                **analysis.model_dump(include={"valid_observations", "data_confidence", "sensor", "start_date", "end_date"}),
            ),
            public_industrial_data=facility.public_industrial_data,
            evidence_sources=[
                EvidenceSourceStatus(source_id=source.source_id, availability=source.availability, reason=source.reason)
                for source in evidence.sources
            ],
            data_gaps=[],
        )
        row.data_gaps = _data_gaps(facility, row)
        rows.append(row)
    return ComparisonResult(consumer_radius_km=RADIUS_KM, facilities=rows, notes=NOTES)
