"""Inventory public NASA CMR metadata for Petrobrazi's favorable draft observations."""

import argparse
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from .process import draft_output, input_file
from .quality import image_identity, utc, utc_text

COLLECTION = "C2076090826-LPCLOUD"
SEARCH = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"
CONCEPT = "https://cmr.earthdata.nasa.gov/search/concepts"
GRANULE = re.compile(
    r"ECOv002_L2T_LSTE_(?P<key>\d{5}_\d{3}_[0-9A-Z]+_\d{8}T\d{6})_(?P<suffix>\d{4}_\d{2})"
)


def observation_key(row):
    orbit, scene, tile, acquired = image_identity(dict(row, datetime_utc=row["acquired_at"]))
    return f"{orbit:05d}_{scene:03d}_{tile}_{acquired:%Y%m%dT%H%M%S}"


def search(keys):
    params = [
        ("collection_concept_id", COLLECTION), ("page_size", 200),
        ("options[readable_granule_name][pattern]", "true"),
        *(("readable_granule_name[]", f"ECOv002_L2T_LSTE_{key}_*") for key in keys),
    ]
    request = Request(f"{SEARCH}?{urlencode(params)}", headers={"User-Agent": "HeatHarvest-RH30/1"})
    with urlopen(request, timeout=15) as response:
        result = json.load(response)
    if result["hits"] != len(result["items"]):
        raise ValueError("Incomplete CMR response. Review the query before accepting any matches.")
    return result["items"]


def group_candidates(items):
    candidates = defaultdict(list)
    for item in items:
        match = GRANULE.fullmatch(item["umm"]["GranuleUR"])
        if not match:
            raise ValueError("Unexpected producer granule naming in the CMR response")
        candidates[match["key"]].append((match["suffix"], item))
    return candidates


def sidecar_links(umm):
    urn = umm["GranuleUR"]
    links = {}
    for link in umm.get("RelatedUrls", []):
        parsed = urlsplit(link["URL"])
        if parsed.scheme != "https" or parsed.netloc != "data.lpdaac.earthdatacloud.nasa.gov":
            continue
        for kind, suffix in (("product_json", ".json"), ("cmr_xml", ".cmr.xml")):
            if parsed.path.rsplit("/", 1)[-1] == urn + suffix:
                links[kind] = link["URL"]
    return links


def summarize_match(row, candidates):
    result = {
        "gee_image_id": row["image_id"], "acquired_at_utc": row["acquired_at"],
        "orbit_id": row["orbit_id"], "scene_id": row["scene_id"], "mgrs_tile": row["tile_id"],
        "solar_class": row["solar"]["class"],
        "nasa_list_geolocation_qa": row["nasa_qa"]["geolocation_flag"],
        "nasa_list_obstruction_status": row["nasa_qa"]["obstruction_status"],
        "cmr_granule": None, "gee_product_revision_link": "unverified",
        "candidate_granule_urs": [item["umm"]["GranuleUR"] for _, item in candidates],
    }
    if len(candidates) != 1:
        result["match_status"] = "ambiguous" if candidates else "missing"
        return result
    suffix, item = candidates[0]
    umm, meta = item["umm"], item["meta"]
    granule = umm.get("DataGranule", {})
    collection = umm.get("CollectionReference", {})
    start = umm.get("TemporalExtent", {}).get("RangeDateTime", {}).get("BeginningDateTime")
    producer_ids = [identifier["Identifier"] for identifier in granule.get("Identifiers", [])
                    if identifier["IdentifierType"] == "ProducerGranuleId"]
    if (
        meta.get("collection-concept-id") != COLLECTION
        or collection.get("ShortName") != "ECO_L2T_LSTE"
        or collection.get("Version") != "002"
        or producer_ids != [umm["GranuleUR"]]
        or not start
        or utc(start).replace(microsecond=0) != utc(row["acquired_at"]).replace(microsecond=0)
    ):
        result["match_status"] = "inconsistent_metadata"
        return result

    attributes = defaultdict(list)
    for attribute in umm.get("AdditionalAttributes", []):
        attributes[attribute["Name"].casefold()].extend(attribute["Values"])
    concept, revision = meta["concept-id"], meta["revision-id"]
    result["match_status"] = "matched"
    result["cmr_granule"] = {
        "producer_granule_id": producer_ids[0], "producer_filename_suffix": suffix,
        "concept_id": concept, "metadata_revision_id": revision,
        "metadata_revision_at_utc": meta.get("revision-date"),
        "umm_url": f"{CONCEPT}/{concept}/{revision}.umm_json",
        "acquisition_start_utc": start,
        "production_timestamp_utc": granule.get("ProductionDateTime"),
        "pge_version": umm.get("PGEVersionClass", {}).get("PGEVersion"),
        "input_granules": umm.get("InputGranules"),
        "reprocessing_history": None,
        "GeolocationAccuracyQA": attributes["geolocationaccuracyqa"] or None,
        "FieldOfViewObstruction": attributes["fieldofviewobstruction"] or None,
        "metadata_sidecars": sidecar_links(umm),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--image-id", action="append", help="Limit to specific favorable observations")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = draft_output(args.output)
        requested = set(args.image_id or [])
        with args.observations.open(encoding="utf-8") as stream:
            rows = [json.loads(line) for line in stream if line.strip()]
        rows = [
            row for row in rows if row["facility_id"] == "plo_001"
            and row["screening"]["favorable_geolocation_conservative"]
            and (not requested or row["image_id"] in requested)
        ]
        keys = [observation_key(row) for row in rows]
        if not keys or len(keys) != len(set(keys)) or requested - {row["image_id"] for row in rows}:
            raise ValueError("Expected distinct, matching favorable Petrobrazi observations")
        grouped = group_candidates(search(keys))
        if grouped.keys() - set(keys):
            raise ValueError("CMR returned unexpected V002 granule identities")
        inventory = [summarize_match(row, grouped[key]) for key, row in zip(keys, rows)]
        counts = dict(Counter(row["match_status"] for row in inventory))
        result = {
            "checked_at_utc": utc_text(dt.datetime.now(dt.UTC)),
            "collection_concept_id": COLLECTION, "cmr_search_endpoint": SEARCH,
            "input": input_file(args.observations, "draft_observations"), "counts": counts,
            "observations": inventory,
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(json.dumps(result, indent=2) + "\n")
        print(json.dumps(counts))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"ECOSTRESS metadata: {error}\n")


if __name__ == "__main__":
    main()
