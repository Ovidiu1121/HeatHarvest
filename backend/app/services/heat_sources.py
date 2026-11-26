from app.models.facility import Coordinates, Facility
from app.models.heat_source import HeatSourceSearchResult, NearbyHeatSource, ThermalEvidenceSummary
from app.services.ranking import RADIUS_KM, find_nearby_consumers


NOTES = [
    "Industrial facilities are listed as potential heat sources based on geographic proximity only, "
    "not as confirmed heat suppliers.",
    "Distances are straight-line (haversine) estimates, not validated pipeline routes.",
]


def _heat_source(facility: Facility, distance_km: float) -> NearbyHeatSource:
    analysis = facility.satellite_analysis
    return NearbyHeatSource(
        **facility.model_dump(include={
            "facility_id", "name", "industrial_sector", "operator", "facility_source_url",
            "coordinates", "public_industrial_data",
        }),
        distance_km=distance_km,
        thermal_evidence=ThermalEvidenceSummary(
            published=analysis.valid_observations > 0,
            **analysis.model_dump(include={
                "valid_observations", "data_confidence", "mean_anomaly_c", "anomaly_frequency",
            }),
        ),
    )


def find_heat_sources(
    latitude: float, longitude: float, facilities: list[Facility], radius_km: float = RADIUS_KM,
) -> HeatSourceSearchResult:
    """Facilities within radius_km of a location, nearest first, using the matching distance method."""
    # The shared radius search skips records whose coordinates are missing.
    candidates = [
        {"coordinates": facility.coordinates.model_dump(), "facility": facility}
        for facility in facilities
    ]
    nearby = find_nearby_consumers(latitude, longitude, candidates, radius_km, round_distance=False)
    return HeatSourceSearchResult(
        location=Coordinates(latitude=latitude, longitude=longitude),
        radius_km=radius_km,
        heat_sources=[_heat_source(match["facility"], match["distance_km"]) for match in nearby],
        notes=NOTES,
    )
