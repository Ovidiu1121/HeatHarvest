import csv
import json
import logging
import re
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from math import isfinite
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.models.facility import FacilityResponse
from app.models.scenario import ScenarioResult


TITLE = "Preliminary Opportunity Assessment"
UNAVAILABLE = "Unavailable"
INK = colors.HexColor("#142B39")
TEAL = colors.HexColor("#00645B")
MUTED = colors.HexColor("#405767")
RULE = colors.HexColor("#D0DFE3")
PALE = colors.HexColor("#F1F6F6")
REGULAR = "HeatHarvestSans"
BOLD = "HeatHarvestSans-Bold"
FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
PILOT_DIR = Path(__file__).resolve().parents[3] / "data" / "pilot"
FACILITY_SOURCES = PILOT_DIR / "facilities.csv"
PDF_LOCK = Lock()
# Examples for the "on-site energy audit" next step. Each firm's own page says it performs energy audits for
# industrial operators in Romania (checked 2026-12-10). They are not partners and have not reviewed any report.
AUDIT_FIRMS = (
    ("TÜV SÜD România", "Electrical, thermal and complex energy audits and energy balances for industrial consumers",
     "https://www.tuvsud.com/ro-ro/industrii/energie/eficienta-energetica/audituri-si-bilanturi-energetice"),
    ("TESROM (Total Energy Solutions SRL)", "Complex energy audits for industrial operators of all categories",
     "https://tesrom.ro/audit-energetic-industrial/"),
)
AUDIT_FIRMS_CHECKED = "2026-12-10"
logger = logging.getLogger(__name__)


def _facility_sources(facility_id: str) -> dict:
    try:
        with FACILITY_SOURCES.open(encoding="utf-8-sig", newline="") as source_file:
            return next(
                (row for row in csv.DictReader(source_file) if row.get("facility_id") == facility_id),
                {},
            )
    except (OSError, UnicodeError, csv.Error) as exc:
        logger.warning("Could not load public facility references (%s)", type(exc).__name__)
        return {}


def _verified_perimeter_source(facility_id: str) -> str | None:
    try:
        with (PILOT_DIR / "perimeters.geojson").open(encoding="utf-8") as source_file:
            features = json.load(source_file)["features"]
        for feature in features:
            properties = feature.get("properties", {})
            if (
                properties.get("facility_id") == facility_id
                and str(properties.get("perimeter_status", "")).startswith("visually_checked_")
            ):
                return properties.get("osm_url")
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        logger.warning("Could not load checked facility perimeters (%s)", type(exc).__name__)
    return None


def _readable_quality_note(note: str) -> str:
    if note.startswith("RH-10 method: anomaly ="):
        return (note.replace("RH-10 method: anomaly = p99 LST of facility AOI", "The analysis compared the 99th-percentile surface temperature in the facility analysis area")
                .replace(" minus p99 LST of built-up reference (ring ", " with the same statistic in nearby built-up reference areas (")
                .replace(" m, 100 m cells >= ", " m from the facility, using 100 m cells with at least ")
                .replace(" ESA WorldCover built-up), same Landsat scene.", " built-up cover in ESA WorldCover) in the same Landsat scene."))

    threshold = re.fullmatch(r"Anomalous observation: p99 anomaly >= (.+?)\. Pilot facilities excluded from reference: \[(.*)\]\.", note)
    if threshold:
        value, ids = threshold.groups()
        facility_ids = [part.strip(" '\"") for part in ids.split(",") if part.strip()]
        excluded = ", ".join(_facility_sources(facility_id).get("name") or facility_id for facility_id in facility_ids)
        sentence = f"An observation met the anomaly threshold when the temperature difference was at least {value}."
        return f"{sentence} {excluded} was excluded from the reference area." if len(facility_ids) == 1 else (
            f"{sentence} Sites excluded from the reference area included {excluded}." if excluded else sentence
        )

    if note.startswith("Seasonal mean p99 anomaly:"):
        seasons = re.findall(r"(\w+) ([+-]?\d+\.\d+ °C) \(n=(\d+), freq ([\d.]+)\)", note)
        if seasons:
            details = " ".join(
                f"{season.capitalize()} averaged {value} ({count} observations, {float(frequency):.0%} met the threshold)."
                for season, value, count, frequency in seasons
            )
            return f"Seasonal mean anomalies varied. {details}"

    confidence = re.fullmatch(r"data_confidence '(\w+)': (.+)", note)
    if confidence:
        rating, explanation = confidence.groups()
        samples = re.match(r"n=(\d+), (.+)", explanation)
        if samples:
            count, explanation = samples.groups()
            explanation = explanation.replace("mean p99 anomaly >= ", "the seasonal mean anomaly reached at least ")
            explanation = re.sub(r"^frequency ([\d.]+), ", lambda match: f"{float(match[1]):.0%} of observations met the anomaly threshold, and ", explanation)
            explanation = re.sub(r"(\d+) season\(s\)", lambda match: "one season" if match[1] == "1" else f"{match[1]} seasons", explanation)
            return f"Scientific confidence was rated {rating} based on {count} usable observations. {explanation[0].upper()}{explanation[1:]}"
        return f"Scientific confidence was {rating} because there were {explanation}"

    if note.startswith("Mean USGS ST uncertainty over usable observations:"):
        return note.replace("Mean USGS ST uncertainty over usable observations:", "The mean USGS surface temperature uncertainty across usable observations was")

    return {
        "Signal is clearest in winter (low solar heating); in summer solar heating of industrial surfaces cannot be separated from process heat.":
            "The temperature contrast was clearest in winter, when solar heating was weaker. In summer, the imagery could not distinguish solar heating of industrial surfaces from process heat.",
        "Thermal resolution ~100 m: small hot units are diluted; p99 covers ~3 thermal pixels.":
            "The thermal imagery resolves features at about 100 m, so small hot units can be diluted by surrounding surfaces. The 99th-percentile statistic represents about three thermal pixels.",
        "Surface temperature anomaly only; not recoverable heat (no MW/MWh derived).":
            "This evidence describes surface temperature differences. Estimating recoverable heat requires separate measurements of industrial heat streams.",
    }.get(note, note)


def _value(value: object, unit: str = "", *, exact: bool = False) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return UNAVAILABLE
    if isinstance(value, float):
        if not isfinite(value):
            return UNAVAILABLE
        if exact and value:
            number = int(value) if abs(value) < 1e16 and value.is_integer() else Decimal(str(value))
            value = f"{number:,}"
        else:
            value = f"{value:,.8g}" if value else "0"
    return f"{value}{' ' + unit if unit else ''}"


def _source_markup(url: str | None, name: str | None = None) -> str:
    if isinstance(url, str) and url:
        try:
            parts = urlsplit(url)
            if parts.scheme in {"https", "http"} and parts.hostname:
                label = escape(name or url)
                return f'<link href={quoteattr(url)} color="#00645B">{label}</link>'
        except ValueError:
            pass
    return escape(name or UNAVAILABLE)


def build_opportunity_report(
    facility: FacilityResponse,
    published: dict | None = None,
    scenario: ScenarioResult | None = None,
) -> bytes:
    sources = _facility_sources(facility.facility_id)
    verified_perimeter_url = _verified_perimeter_source(facility.facility_id)
    # ReportLab's registered TrueType fonts are shared across documents.
    with PDF_LOCK:
        if REGULAR not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(BOLD, FONT_DIR / "NotoSans-Bold.ttf"))
            pdfmetrics.registerFont(TTFont(REGULAR, FONT_DIR / "NotoSans-Regular.ttf"))
        return _render(facility, sources, verified_perimeter_url, published, scenario)


def _render(facility, sources, verified_perimeter_url, published, scenario):
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=46, rightMargin=46, topMargin=66, bottomMargin=52,
        title=f"HeatHarvest | {TITLE} | {facility.name}", author="HeatHarvest",
    )
    body = ParagraphStyle("Body", fontName=REGULAR, fontSize=9.5, leading=14, textColor=INK, spaceAfter=7)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=11, spaceAfter=0)
    cell = ParagraphStyle("Cell", parent=small, fontSize=8.5, leading=12)
    header = ParagraphStyle("Table header", parent=cell, fontName=BOLD, textColor=colors.white)
    heading = ParagraphStyle(
        "Section", parent=body, fontName=BOLD, fontSize=14, leading=19, textColor=TEAL,
        spaceBefore=12, spaceAfter=7, keepWithNext=True,
    )
    title = ParagraphStyle("Title", parent=body, fontName=BOLD, fontSize=26, leading=32, spaceAfter=10)
    label = ParagraphStyle("Label", parent=body, fontName=BOLD, fontSize=11, leading=16, textColor=TEAL)
    story = []

    def text(value: str, style=body):
        story.append(Paragraph(escape(value), style))

    def table(headers, rows, fractions, padding=5):
        data = [[Paragraph(escape(value), header) for value in headers]]
        data.extend([value if isinstance(value, Paragraph) else Paragraph(escape(value), cell) for value in row]
                    for row in rows)
        layout = LongTable(data, colWidths=[document.width * value for value in fractions], repeatRows=1)
        layout.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), TEAL),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PALE, colors.white]),
            ("LINEBELOW", (0, 1), (-1, -1), 0.35, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), padding),
            ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
        ]))
        story.extend((layout, Spacer(1, 8)))

    def consumer_table(consumers):
        evidence_labels = {"confirmed": "Public-source verified site", "osm_tagged": "OSM-tagged candidate"}
        table(("Potential consumer", "Category", "Distance", "Site evidence", "Source"), [
            (match.name, "Possible drying" if match.category == "drying" else match.category.replace("_", " "),
             _value(round(match.distance_km, 3) if match.distance_km is not None else None, "km"),
             evidence_labels.get(match.certainty, UNAVAILABLE),
             Paragraph(_source_markup(match.source_url, match.source_name or ("View source" if match.source_url else None)), cell))
            for match in consumers
        ], (0.33, 0.19, 0.12, 0.21, 0.15))

    text(TITLE, label)
    text(facility.name, title)
    text(f"Facility {facility.facility_id}  |  Generated {datetime.now(UTC):%Y-%m-%d} (UTC)")
    text("1. Facility profile", heading)
    industrial = facility.public_industrial_data
    table(("Facility information", "Published value"), (
        ("Industrial sector", _value(facility.industrial_sector)),
        ("Latitude / longitude (WGS84)", f"{_value(facility.coordinates.latitude, '°')} / {_value(facility.coordinates.longitude, '°')}"),
        ("Reported electricity", _value(industrial.reported_electricity_mwh_per_year, "MWh/year")),
        ("Reported heat", _value(industrial.reported_heat_mwh_per_year, "MWh/year")),
        ("Industrial reporting year", _value(industrial.report_year)),
    ), (0.43, 0.57))

    text("2. Landsat surface temperature evidence", heading)
    analysis = facility.satellite_analysis
    metadata = published["metadata"] if published else {}
    if analysis.valid_observations == 0:
        text("Published Landsat observations are unavailable for this facility.")
    table(("Indicator", "Published value"), (
        ("Sensor", _value(analysis.sensor)),
        ("Observation period", f"{_value(analysis.start_date)} to {_value(analysis.end_date)}"),
        ("Usable observations published", _value(analysis.valid_observations)),
        ("Mean surface temperature anomaly", _value(analysis.mean_anomaly_c, "°C")),
        ("Anomaly frequency", _value(analysis.anomaly_frequency * 100 if analysis.anomaly_frequency is not None else None, "%")),
        ("Satellite scientific confidence", UNAVAILABLE if analysis.data_confidence == "unknown" else _value(analysis.data_confidence)),
        ("Anomaly threshold", _value(metadata.get("anomaly_threshold_c"), "°C")),
    ), (0.48, 0.52))
    text("Landsat measures surface temperature. Estimating recoverable heat requires separate measurements of industrial heat streams.")
    if metadata.get("anomaly_definition"):
        text(f"Published anomaly method: {metadata['anomaly_definition']}")
    if analysis.valid_observations and not published:
        text("Individual published observations are unavailable for export. The table above uses the facility summary.")

    story.append(PageBreak())
    if analysis.quality_notes:
        text("Landsat quality and uncertainty", heading)
        for note in analysis.quality_notes:
            text(_readable_quality_note(note))

    text("3. Consumer matching and geographic ranking", heading)
    inventory = facility.consumer_inventory_status
    ranking = facility.ranking
    table(("Geographic assessment", "Result"), (
        ("Consumer inventory coverage", inventory.capitalize()),
        ("Preliminary opportunity score", _value(ranking.opportunity_score, "/ 100")),
        ("Inventory confidence score", _value(ranking.confidence_score, "/ 100")),
    ), (0.52, 0.48))
    consumers = facility.nearby_consumers
    consumer_appendix = len(consumers) > 5
    if consumers:
        text(f"{len(consumers)} potential consumers were identified within 10 km. Heat demand and potential connections require separate verification.")
        if consumer_appendix:
            nearest = consumers[0]
            text(f"The closest identified site is {nearest.name}. The consumer appendix lists every match.")
        else:
            consumer_table(consumers)
    elif not ranking.reasons:
        text({
            "complete": "The completed search found no potential consumers within 10 km.",
            "unavailable": "The RH-11 consumer inventory is unavailable. Nearby consumers cannot be confirmed.",
            "incomplete": "No valid matches are available from the incomplete search.",
        }[inventory])
    for reason in ranking.reasons:
        text(reason)
    text("The geographic score prioritizes investigation within a 10 km radius. Haversine distances are straight-line estimates. Route and connection feasibility require separate assessment.")

    if analysis.quality_notes:
        story.append(PageBreak())
    text("4. Energy scenario", heading)
    if scenario is None:
        text("No scenario assumptions supplied.")
    else:
        text("Assumption-based estimate using inputs explicitly supplied for this report.")
        rows = [
            ("Assumed thermal power", _value(scenario.thermal_power_mw, "MW", exact=True)),
            ("Operating hours", _value(scenario.hours_per_year, "h/year", exact=True)),
            ("Delivered fraction", _value(scenario.delivered_fraction, exact=True)),
            ("Estimated delivered energy", _value(scenario.estimated_delivered_mwh_year, "MWh/year")),
        ]
        if scenario.price_eur_per_mwh is not None:
            rows.extend([
                ("User-supplied energy price", _value(scenario.price_eur_per_mwh, "EUR/MWh", exact=True)),
                ("Indicative gross energy value", _value(scenario.indicative_gross_energy_value_eur_year, "EUR/year")),
            ])
        table(("Assumption or model output", "Value"), rows, (0.58, 0.42))
        text("Delivered energy = assumed thermal power × operating hours × delivered fraction. The scenario excludes investment and operating costs, net savings, and project feasibility.")

    text("5. Public sources", heading)
    aoi = metadata.get("aoi")
    perimeter_url = aoi.get("perimeter_source") if isinstance(aoi, dict) else None
    source_rows = [("Facility identification", sources.get("source_url"))]
    if verified_perimeter_url:
        source_rows.append(("Facility location (visually checked perimeter, © OpenStreetMap contributors)", verified_perimeter_url))
    source_rows.extend([
        ("Coordinate point (original source)", sources.get("coordinate_source_url")),
        ("Reported industrial figures", industrial.source_url),
    ])
    if perimeter_url and perimeter_url != verified_perimeter_url:
        source_rows.append(("Analysis perimeter (© OpenStreetMap contributors)", perimeter_url))
    table(("Evidence", "Public reference"), [
        (name, Paragraph(_source_markup(url), cell)) for name, url in source_rows
    ], (0.36, 0.64))
    coordinate_check = re.match(r"visually_checked_(\d{4}-\d{2}-\d{2})", sources.get("coordinate_status") or "")
    if coordinate_check:
        text(f"The pilot team visually checked the coordinate point on {coordinate_check[1]}.")
    if analysis.valid_observations:
        text("Satellite data: USGS Landsat 8/9 Collection 2 Level 2. Built-up reference classification: ESA WorldCover 2021.")

    text("6. Next step: on-site energy audit", heading)
    text("This report screens the site from public and satellite data. Whether heat can be recovered can only be "
         "established on site. An industrial energy audit should:")
    for step in (
        "measure heat-stream temperatures and flow rates, and confirm operating hours and seasonal availability;",
        "verify the heat demand, delivery temperature and seasonal load of nearby consumers;",
        "then assess the connection route, scale and costs.",
    ):
        story.append(Paragraph(escape(step), body, bulletText="•"))
    text("In Romania, Law 121/2014 on energy efficiency requires large energy consumers to have an energy audit "
         "every four years, carried out by an auditor or energy services company authorised under the law. "
         "An existing audit for this site may already contain some of these measurements.")
    table(("Examples of firms offering industrial energy audits in Romania", "Service"), [
        (Paragraph(_source_markup(url, name), cell), service) for name, service, url in AUDIT_FIRMS
    ], (0.42, 0.58))
    text(f"For information only, as listed on each firm's website on {AUDIT_FIRMS_CHECKED}. These firms are not "
         "HeatHarvest partners and have not reviewed this report. Other authorised auditors exist; check the "
         "auditor's authorisation before engaging.", small)

    if published:
        story.append(PageBreak())
        text("Appendix · Published Landsat observations", heading)
        text("Usable observations only. Surface temperature uncertainty is the published mean estimate in kelvin (K).")
        table(("Date", "Sensor", "P99 anomaly (°C)", "ST uncertainty (K)", "Anomalous"), [
            (_value(row.get("date")), _value(row.get("sensor")), _value(row.get("anomaly_p99_c")),
             _value(row.get("st_uncertainty_mean_k")),
             "Yes" if row.get("anomalous") is True else "No" if row.get("anomalous") is False else UNAVAILABLE)
            for row in published["observations"]
        ], (0.20, 0.18, 0.22, 0.24, 0.16), padding=3)

    if consumer_appendix:
        story.append(PageBreak())
        text("Appendix · Potential heat consumers", heading)
        text("Sites are ordered by distance. OSM means OpenStreetMap. Heat demand and potential connections require separate verification.")
        consumer_table(consumers)

    def page_frame(canvas, doc):
        width, height = A4
        canvas.setStrokeColor(RULE)
        canvas.line(46, height - 48, width - 46, height - 48)
        canvas.line(46, 40, width - 46, 40)
        canvas.setFillColor(TEAL)
        canvas.setFont(BOLD, 13)
        canvas.drawString(46, height - 37, "HeatHarvest")
        canvas.setFillColor(MUTED)
        canvas.setFont(REGULAR, 8)
        canvas.drawString(46, 27, "Preliminary assessment")
        canvas.drawRightString(width - 46, 27, f"Page {doc.page}")

    document.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return buffer.getvalue()
