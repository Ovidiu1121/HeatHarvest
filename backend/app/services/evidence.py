import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath

from pydantic import ValidationError

from app.models.evidence import (
    ECOSTRESS_PUBLICATION_DIR,
    LANDSAT_CONTRAST_FREQUENCY,
    LANDSAT_MEAN_CONTRAST,
    EvidenceCoverage,
    EvidenceProcessing,
    EvidenceProvenance,
    EvidencePublicationBatch,
    EvidenceQuality,
    EvidenceRecord,
    EvidenceResponse,
    EvidenceScope,
    EvidenceSource,
    EvidenceSourceResult,
    EvidenceTime,
    ReferenceArea,
    ThermalDetails,
)
from app.models.facility import Facility


logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[3]
LANDSAT_DIR = ROOT / "data/pilot/landsat"
ECOSTRESS_DIR = ROOT / ECOSTRESS_PUBLICATION_DIR
LANDSAT_CATALOG = "data/pilot/facilities.json"
LANDSAT_CONTRAST = "p99(facility AOI) - p99(built-up reference), same scene, °C"
FACILITY_FILE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}")


def _publication_path(directory: Path, facility_id: str, suffix: str) -> Path:
    if FACILITY_FILE_ID.fullmatch(facility_id) is None:
        raise ValueError("Facility ID is unsuitable for evidence publication storage")
    path = directory / f"{facility_id}{suffix}.json"
    if PureWindowsPath(path.name).is_reserved() or path.resolve() != path:
        raise ValueError("Evidence publications must be regular files at the expected path")
    return path


def _read_landsat_metadata(facility_id: str) -> tuple[ReferenceArea, float, datetime]:
    path = _publication_path(LANDSAT_DIR, facility_id, "_anomalies")
    data = json.loads(path.read_text(encoding="utf-8"))
    metadata = data.get("metadata") if isinstance(data, dict) else None
    if not isinstance(metadata, dict) or metadata.get("facility_id") != facility_id:
        raise ValueError("Landsat metadata must match the facility")
    if metadata.get("anomaly_definition") != LANDSAT_CONTRAST:
        raise ValueError("Landsat anomaly metadata does not match the RH-10 method")
    reference = metadata.get("reference")
    if not isinstance(reference, dict) or reference.get("facility_id") != facility_id:
        raise ValueError("Landsat reference must match the facility")
    geometry = f"data/pilot/aoi/{facility_id}_reference_built.geojson"
    area = ReferenceArea(
        definition="Built-up cells in the facility reference ring, excluding buffered neighbouring pilot facilities.",
        geometry_ref=geometry if (ROOT / geometry).is_file() else None,
        inner_m=reference["inner_m"],
        outer_m=reference["outer_m"],
        neighbour_buffer_m=reference.get("neighbour_buffer_m"),
        excluded_facility_ids=reference["excluded_pilot_facilities"],
        classification=reference["worldcover"],
        classification_grid_m=100,
        minimum_built_fraction=reference["built_min_fraction_100m"],
        ring_area_ha=reference.get("ring_area_ha"),
    )
    threshold = ThermalDetails(threshold_c=metadata.get("anomaly_threshold_c")).threshold_c
    generated = metadata.get("generated_at_utc")
    if (
        area.inner_m is None or area.outer_m is None or area.classification is None
        or area.minimum_built_fraction is None or threshold is None or not isinstance(generated, str)
    ):
        raise ValueError("Landsat method metadata is incomplete")
    timestamp = datetime.fromisoformat(generated)
    if timestamp.utcoffset() != timedelta(0):
        raise ValueError("Landsat processing timestamp must use UTC")
    return area, threshold, timestamp


def _landsat_count(facility: Facility) -> int | None:
    summary = facility.satellite_analysis
    if "valid_observations" not in summary.model_fields_set:
        return None
    if summary.valid_observations > 0:
        return summary.valid_observations
    # The facility builder can serialize a Pydantic default into the catalog.
    # Confirm an explicit zero against the original per-facility publication.
    try:
        path = _publication_path(LANDSAT_DIR, facility.facility_id, "_satellite_analysis")
        published = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        return None
    if (
        isinstance(published, dict) and published.get("sensor") == summary.sensor
        and type(published.get("valid_observations")) is int and published["valid_observations"] == 0
    ):
        return 0
    return None


def _landsat_result(facility: Facility) -> EvidenceSourceResult:
    analysis = facility.satellite_analysis
    if (analysis.sensor or "").casefold() != "landsat 8/9":
        return EvidenceSourceResult(
            source_id="landsat", availability="missing", reason="No canonical Landsat summary for this facility.",
            records=[],
        )

    facility_id = facility.facility_id
    count = _landsat_count(facility)
    try:
        reference, threshold, generated = _read_landsat_metadata(facility_id)
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        logger.warning("Landsat evidence metadata unavailable (%s)", type(exc).__name__)
        reference, threshold, generated = None, None, None

    source = EvidenceSource(
        id="landsat",
        name="USGS Landsat 8/9",
        product_id="Collection 2 Level-2 Surface Temperature",
        product_version="2",
        collection_ids=["LANDSAT/LC08/C02/T1_L2", "LANDSAT/LC09/C02/T1_L2"],
        url="https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products",
    )
    geometry = f"data/pilot/aoi/{facility_id}_aoi.geojson"
    scope = EvidenceScope(
        kind="facility", id=facility_id, support="facility_aoi",
        geometry_ref=geometry if FACILITY_FILE_ID.fullmatch(facility_id) and (ROOT / geometry).is_file() else None,
        nominal_resolution_m=100, grid_spacing_m=30,
    )
    time = EvidenceTime(start_date=analysis.start_date, end_date=analysis.end_date)
    quality = EvidenceQuality(confidence=analysis.data_confidence, limitations=analysis.quality_notes)
    inputs = [f"data/pilot/landsat/{facility_id}_anomalies.json"] if reference is not None else []
    provenance = EvidenceProvenance(
        artifact_ref=LANDSAT_CATALOG,
        artifact_locator=f"facility_id={facility_id}; satellite_analysis",
        inputs=inputs,
        attribution="USGS Landsat. Reference classification: ESA WorldCover 2021 v200. "
                    "Facility geometry: © OpenStreetMap contributors (ODbL).",
    )

    indicators = (
        (LANDSAT_MEAN_CONTRAST, analysis.mean_anomaly_c, "°C",
         f"Mean across usable published scenes of {LANDSAT_CONTRAST}."),
        (LANDSAT_CONTRAST_FREQUENCY, analysis.anomaly_frequency, "1",
         f"Fraction of usable published scenes with {LANDSAT_CONTRAST} >= the anomaly threshold."),
    )
    records = [
        EvidenceRecord(
            evidence_id=f"landsat:c2:{facility_id}:RH-10:{indicator}:{time.start_date}:{time.end_date}",
            category="thermal", level="summary", source=source, scope=scope, time=time,
            indicator=indicator, value=value, unit=unit, value_class="satellite_derived",
            availability="available" if value is not None else "missing",
            reason=None if value is not None else "This indicator is absent from the published Landsat summary.",
            valid_observation_count=count, quality=quality,
            processing=EvidenceProcessing(
                method_id="RH-10", definition=definition, processed_at=generated, reference_area=reference,
            ),
            thermal=ThermalDetails(platform=analysis.sensor, threshold_c=threshold),
            provenance=provenance, publication_status="approved",
        )
        for indicator, value, unit, definition in indicators
    ]
    complete = (
        reference is not None and scope.geometry_ref is not None
        and time.start_date is not None and time.end_date is not None and count is not None
        and all(record.availability == "available" for record in records)
    )
    return EvidenceSourceResult(
        source_id="landsat",
        availability="complete" if complete else "incomplete",
        reason=None if complete else "The Landsat publication has missing values or incomplete lineage.",
        coverage_scope=EvidenceCoverage(
            description="RH-10 indicators for the usable observations in the published Landsat period.",
            artifact_ref=LANDSAT_CATALOG,
        ),
        records=records,
    )


def _ecostress_result(facility_id: str, existing_ids: set[str]) -> EvidenceSourceResult:
    try:
        path = _publication_path(ECOSTRESS_DIR, facility_id, "")
        batch = EvidencePublicationBatch.model_validate_json(path.read_text(encoding="utf-8"))
        if batch.facility_id != facility_id or any(record.evidence_id in existing_ids for record in batch.records):
            raise ValueError("ECOSTRESS publication conflicts with the requested facility or existing evidence")
    except FileNotFoundError:
        return EvidenceSourceResult(
            source_id="ecostress", availability="missing", records=[],
            reason="No approved ECOSTRESS publication from RH-30 is available for this facility.",
        )
    except (OSError, ValueError, RuntimeError) as exc:
        logger.warning("ECOSTRESS publication unavailable (%s)", type(exc).__name__)
        return EvidenceSourceResult(
            source_id="ecostress", availability="unavailable", records=[],
            reason="The ECOSTRESS publication could not be read or failed validation.",
        )
    return EvidenceSourceResult(
        source_id=batch.source_id, availability=batch.availability, reason=batch.reason,
        coverage_scope=batch.coverage_scope, approval_ref=batch.approval_ref, records=batch.records,
    )


def get_facility_evidence(facility: Facility) -> EvidenceResponse:
    try:
        landsat = _landsat_result(facility)
    except ValidationError as exc:
        logger.warning("Landsat evidence unavailable (%s)", type(exc).__name__)
        landsat = EvidenceSourceResult(
            source_id="landsat", availability="unavailable", records=[],
            reason="The canonical Landsat summary failed evidence validation.",
        )
    ecostress = _ecostress_result(facility.facility_id, {record.evidence_id for record in landsat.records})
    return EvidenceResponse(schema_version=1, facility_id=facility.facility_id, sources=[landsat, ecostress])
