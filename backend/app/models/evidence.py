from datetime import date, datetime, timedelta
from typing import Annotated, Literal, Self
from urllib.parse import parse_qsl, urlsplit

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator


def _repository_reference(value: str) -> str:
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError("Use a repository-relative reference without path traversal")
    return value


def _public_url(value: str) -> str:
    url = urlsplit(value)
    if not url.hostname or "\\" in value or url.username is not None or url.password is not None:
        raise ValueError("Use a public HTTP(S) URL without credentials")
    sensitive = {
        "access_key", "api_key", "apikey", "auth", "authorization", "credential",
        "key", "map_key", "password", "secret", "sig", "signature", "token",
    }
    for key, _ in parse_qsl(url.query):
        key = key.lower().replace("-", "_")
        if set(key.split("_")) & sensitive or key in sensitive or key.startswith("x_amz_"):
            raise ValueError("Use a public URL without credential query parameters")
    return value


def _utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("Timestamp must use UTC")
    return value


Nonblank = Annotated[str, Field(min_length=1, pattern=r"\S")]
RepositoryRef = Annotated[
    str, Field(pattern=r"^(data|docs|processing)/[A-Za-z0-9_./-]+$"), AfterValidator(_repository_reference),
]
PublicURL = Annotated[
    str, Field(pattern=r"^https?://[^/\s?#@]+([/?#][^\s]*)?$"), AfterValidator(_public_url),
]
UTCDateTime = Annotated[AwareDatetime, AfterValidator(_utc)]
SchemaVersion = Annotated[int, Field(ge=1, le=1)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Positive = Annotated[float, Field(gt=0)]
Nonnegative = Annotated[float, Field(ge=0)]
Count = Annotated[int, Field(ge=0)]
Year = Annotated[int, Field(ge=1, le=9999)]
SourceAvailability = Literal["missing", "unavailable", "incomplete", "complete"]

LANDSAT_MEAN_CONTRAST = "mean_p99_lst_contrast"
LANDSAT_CONTRAST_FREQUENCY = "p99_lst_contrast_frequency"
ECOSTRESS_SCENE_CONTRAST = "median_lst_contrast"
ECOSTRESS_COHORT_CONTRAST = "median_of_scene_median_lst_contrasts"
ECOSTRESS_PRODUCT = "ECO_L2T_LSTE.002"
ECOSTRESS_PUBLICATION_DIR = "data/pilot/evidence/ecostress"
_THERMAL_INDICATORS = {
    LANDSAT_MEAN_CONTRAST: ("landsat", "summary", "°C"),
    LANDSAT_CONTRAST_FREQUENCY: ("landsat", "summary", "1"),
    ECOSTRESS_SCENE_CONTRAST: ("ecostress", "observation", "°C"),
    ECOSTRESS_COHORT_CONTRAST: ("ecostress", "summary", "°C"),
}
_OTHER_INDICATOR_UNITS = {
    "electricity_generation": {"MWh/year"},
    "electricity_consumption": {"MWh/year"},
    "building_heat_demand": {"GWh/year", "MWh/year"},
    "district_heating_area_demand": {"GWh/year", "MWh/year"},
    "brightness_temperature": {"K"},
    "fire_radiative_power": {"MW"},
    "air_temperature_2m": {"°C", "K"},
}


class EvidenceModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class EvidenceSource(EvidenceModel):
    id: Nonblank
    name: Nonblank
    product_id: Nonblank | None = None
    product_version: Nonblank | None = None
    record_id: Nonblank | None = None
    collection_ids: list[Nonblank] = Field(default_factory=list)
    url: PublicURL | None = None


class EvidenceScope(EvidenceModel):
    kind: Literal["facility", "area"]
    id: Nonblank
    support: Nonblank | None = None
    geometry_ref: RepositoryRef | None = None
    crs: Nonblank | None = None
    nominal_resolution_m: Positive | None = None
    grid_spacing_m: Positive | None = None


class EvidenceTime(EvidenceModel):
    acquired_at: UTCDateTime | None = None
    observation_date: date | None = None
    start_date: date | None = None
    end_date: date | None = None
    reference_year: Year | None = None
    publication_year: Year | None = None

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("Observation start date must precede or equal the end date")
        acquired_date = self.acquired_at.date() if self.acquired_at is not None else None
        if acquired_date is not None and self.observation_date is not None and acquired_date != self.observation_date:
            raise ValueError("Observation date must match the UTC acquisition date")
        observed = acquired_date or self.observation_date
        if observed is not None and (
            (self.start_date is not None and observed < self.start_date)
            or (self.end_date is not None and observed > self.end_date)
        ):
            raise ValueError("Observation date must be within the observation period")
        return self


class ReferenceArea(EvidenceModel):
    definition: Nonblank
    geometry_ref: RepositoryRef | None = None
    inner_m: Nonnegative | None = None
    outer_m: Positive | None = None
    neighbour_buffer_m: Nonnegative | None = None
    excluded_facility_ids: list[Nonblank] = Field(default_factory=list)
    classification: Nonblank | None = None
    classification_grid_m: Positive | None = None
    minimum_built_fraction: Fraction | None = None
    ring_area_ha: Positive | None = None

    @model_validator(mode="after")
    def check_ring(self) -> Self:
        if self.inner_m is not None and self.outer_m is not None and self.inner_m >= self.outer_m:
            raise ValueError("Reference ring outer radius must exceed its inner radius")
        return self


class EvidenceProcessing(EvidenceModel):
    method_id: Nonblank
    definition: Nonblank
    version: Nonblank | None = None
    processed_at: UTCDateTime | None = None
    reference_area: ReferenceArea | None = None


class EvidenceUncertainty(EvidenceModel):
    statistic: Nonblank
    value: Nonnegative
    unit: Nonblank
    target: Literal["retrieval", "indicator"]
    support: Nonblank | None = None
    propagation_method: Nonblank | None = None


class EvidenceQuality(EvidenceModel):
    screening_profile: Nonblank | None = None
    screening_status: Literal["passed", "failed", "not_assessed"] | None = None
    validation_status: Literal["unassessed", "provisional", "reviewed", "field_validated"] | None = None
    confidence: Nonblank | None = None
    limitations: list[Nonblank] = Field(default_factory=list)
    uncertainty: list[EvidenceUncertainty] = Field(default_factory=list)


class EcostressQuality(EvidenceModel):
    orbit_id: Nonblank | None = None
    tile_id: Nonblank | None = None
    cloud_filtered: bool | None = None
    water_filtered: bool | None = None
    qc: Count | None = None
    coverage_rule: Nonblank | None = None
    aoi_coverage_fraction: Fraction | None = None
    reference_coverage_fraction: Fraction | None = None
    geolocation_quality: Literal["best", "good", "suspect", "poor", "conflicting"] | None = None
    geolocation_source: Nonblank | None = None
    obstruction_list_match: bool | None = None
    obstruction_status: Literal["reported", "verified_clear"] | None = None
    obstruction_source: Nonblank | None = None

    @model_validator(mode="after")
    def check_quality(self) -> Self:
        if self.obstruction_status == "verified_clear" and (
            self.obstruction_list_match is True or self.obstruction_source is None
        ):
            raise ValueError("Verified clear obstruction status requires affirmative source evidence")
        if self.coverage_rule is None and (
            self.aoi_coverage_fraction is not None or self.reference_coverage_fraction is not None
        ):
            raise ValueError("Describe the rule underlying ECOSTRESS pixel coverage fractions")
        return self


class ThermalDetails(EvidenceModel):
    platform: Nonblank | None = None
    scene_id: Nonblank | None = None
    time_class: Literal["day", "night", "twilight"] | None = None
    threshold_c: float | None = None
    ecostress: EcostressQuality | None = None


class EvidenceProvenance(EvidenceModel):
    artifact_ref: RepositoryRef
    artifact_locator: Nonblank | None = None
    inputs: list[RepositoryRef] = Field(default_factory=list)
    product_produced_at: UTCDateTime | None = None
    license: Nonblank | None = None
    license_url: PublicURL | None = None
    attribution: Nonblank | None = None


class EvidenceRecord(EvidenceModel):
    evidence_id: Nonblank
    category: Literal["thermal", "industrial", "heat_demand", "thermal_detection", "meteorology"]
    level: Literal["summary", "observation"]
    source: EvidenceSource
    scope: EvidenceScope
    time: EvidenceTime | None = None
    indicator: Nonblank
    value: float | None
    unit: Nonblank | None
    value_class: Literal[
        "measured", "satellite_derived", "modeled", "reanalysis", "reported", "assumption_based",
    ] | None
    availability: Literal["available", "missing", "unavailable"]
    reason: Nonblank | None = None
    valid_observation_count: Count | None = None
    processing: EvidenceProcessing | None = None
    quality: EvidenceQuality | None = None
    thermal: ThermalDetails | None = None
    provenance: EvidenceProvenance
    publication_status: Literal["draft", "research", "approved"]

    @model_validator(mode="after")
    def check_record(self) -> Self:
        if not (self.source.record_id or self.source.product_id or self.source.collection_ids or self.source.url):
            raise ValueError("Evidence requires an original source identifier or URL")
        if self.availability == "available":
            if self.value is None or self.unit is None or self.value_class is None or self.reason is not None:
                raise ValueError("Available values require a number, unit and class with no missing-data reason")
        elif self.value is not None or self.reason is None:
            raise ValueError("Missing or unavailable values require a null value and a reason")

        units = _OTHER_INDICATOR_UNITS.get(self.indicator)
        if units is not None and self.unit is not None and self.unit not in units:
            raise ValueError("Unit does not match the indicator")
        thermal_indicator = _THERMAL_INDICATORS.get(self.indicator)
        if thermal_indicator is not None:
            self._check_thermal_indicator(*thermal_indicator)
        if self.thermal is not None and self.thermal.ecostress is not None and self.source.id != "ecostress":
            raise ValueError("ECOSTRESS-specific metadata requires an ECOSTRESS source")
        return self

    def _check_thermal_indicator(self, source_id: str, level: str, unit: str) -> None:
        if self.source.id != source_id or self.level != level or self.category != "thermal":
            raise ValueError("Thermal indicator does not match the source, category or level")
        if self.unit not in {None, unit} or self.value_class not in {None, "satellite_derived"}:
            raise ValueError("Thermal indicator has an incompatible unit or value classification")
        if self.value is not None and self.valid_observation_count == 0:
            raise ValueError("An available thermal statistic requires usable observations")
        if self.indicator == LANDSAT_CONTRAST_FREQUENCY and self.value is not None and not 0 <= self.value <= 1:
            raise ValueError("Anomaly frequency must be between zero and one")
        if self.indicator == ECOSTRESS_SCENE_CONTRAST and (
            self.time is None or self.time.acquired_at is None or self.source.record_id is None
        ):
            raise ValueError("An ECOSTRESS scene contrast requires UTC acquisition time and original scene ID")
        if self.indicator != LANDSAT_CONTRAST_FREQUENCY and self.quality is not None:
            for uncertainty in self.quality.uncertainty:
                if uncertainty.target == "indicator" and uncertainty.propagation_method is None:
                    raise ValueError("Contrast uncertainty requires a documented propagation method")


class EvidenceCoverage(EvidenceModel):
    description: Nonblank
    artifact_ref: RepositoryRef


def _check_source_availability(
    availability: SourceAvailability,
    reason: str | None,
    scope: EvidenceCoverage | None,
    records: list[EvidenceRecord],
) -> None:
    if availability == "complete":
        if scope is None or reason is not None or any(record.availability != "available" for record in records):
            raise ValueError("Complete coverage requires a declared scope and only available records")
    elif reason is None:
        raise ValueError("A missing, unavailable or incomplete source requires a reason")
    if availability in {"missing", "unavailable"} and (scope is not None or records):
        raise ValueError("A missing or unavailable source cannot claim coverage or contain records")


class EvidenceSourceResult(EvidenceModel):
    source_id: Nonblank
    availability: SourceAvailability
    reason: Nonblank | None = None
    coverage_scope: EvidenceCoverage | None = None
    approval_ref: RepositoryRef | None = None
    records: list[EvidenceRecord]

    @model_validator(mode="after")
    def check_records(self) -> Self:
        _check_source_availability(self.availability, self.reason, self.coverage_scope, self.records)
        if self.availability in {"missing", "unavailable"} and self.approval_ref is not None:
            raise ValueError("A missing or unavailable source cannot claim publication approval")
        if any(record.source.id != self.source_id or record.publication_status != "approved" for record in self.records):
            raise ValueError("Source results may include only approved records from the declared source")
        return self


class EvidenceResponse(EvidenceModel):
    schema_version: SchemaVersion
    facility_id: Nonblank
    sources: list[EvidenceSourceResult]

    @model_validator(mode="after")
    def check_sources(self) -> Self:
        if len({source.source_id for source in self.sources}) != len(self.sources):
            raise ValueError("Evidence sources must be unique")
        ids = set()
        for source in self.sources:
            for record in source.records:
                if record.scope.kind != "facility" or record.scope.id != self.facility_id:
                    raise ValueError("Evidence record belongs to a different scope")
                if record.evidence_id in ids:
                    raise ValueError("Evidence IDs must be unique")
                ids.add(record.evidence_id)
        return self


class EvidencePublicationBatch(EvidenceModel):
    schema_version: SchemaVersion
    source_id: Literal["ecostress"]
    facility_id: Nonblank
    publication_status: Literal["approved"]
    approval_ref: RepositoryRef
    coverage_scope: EvidenceCoverage
    availability: Literal["incomplete", "complete"]
    reason: Nonblank | None = None
    records: list[EvidenceRecord]

    @model_validator(mode="after")
    def check_records(self) -> Self:
        _check_source_availability(self.availability, self.reason, self.coverage_scope, self.records)
        if self.approval_ref.startswith("data/research/"):
            raise ValueError("A research artifact cannot authorize publication")
        artifact = f"{ECOSTRESS_PUBLICATION_DIR}/{self.facility_id}.json"
        if self.coverage_scope.artifact_ref != artifact:
            raise ValueError("Coverage must refer to the facility's ECOSTRESS publication")
        if len({record.evidence_id for record in self.records}) != len(self.records):
            raise ValueError("Evidence IDs must be unique within the batch")
        for record in self.records:
            if (
                record.publication_status != "approved"
                or record.source.id != self.source_id
                or record.scope.kind != "facility"
                or record.scope.id != self.facility_id
                or record.provenance.artifact_ref != artifact
            ):
                raise ValueError("Publication records must be approved and match the source and facility")
            self._check_ecostress_summary(record)
        return self

    def _check_ecostress_summary(self, record: EvidenceRecord) -> None:
        if (
            record.indicator != ECOSTRESS_COHORT_CONTRAST
            or record.source.product_id != ECOSTRESS_PRODUCT
            or record.source.product_version != "002"
            or record.scope.nominal_resolution_m not in {None, 70}
            or record.thermal is None or record.thermal.time_class is None
            or record.processing is None or record.processing.reference_area is None
            or record.time is None or record.time.start_date is None or record.time.end_date is None
            or record.time.acquired_at is not None or record.time.observation_date is not None
        ):
            raise ValueError("Publication requires a v002 ECOSTRESS cohort contrast with time class, period and method")
        if self.availability == "complete" and (
            record.valid_observation_count is None or record.scope.nominal_resolution_m is None
        ):
            raise ValueError("Complete ECOSTRESS summaries require observation count and nominal resolution")


class EvidenceError(EvidenceModel):
    detail: str
