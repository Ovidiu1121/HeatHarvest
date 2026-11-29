"""Acquisition identity, NASA list matching and RH-27 solar thresholds."""

import calendar
import datetime as dt
import math
import re
from collections import defaultdict

IMAGE_ID = re.compile(r"(?P<time>\d{4}_\d{2}_\d{2}_\d{6})_(?P<orbit>\d+)_(?P<scene>\d+)_(?P<tile>\w+)")
OBSTRUCTION = re.compile(
    r'ORB=(\d+) SCN=(\d+) t1=(\S+) t2=(\S+) FOV_OBST=(\w+)(?: GeolocationAccuracyQA="([^"]+)")?'
)
GEOLOCATION = re.compile(
    r'ECOv002_L1B_GEO_(\d+)_(\d+)_(\d{8}T\d{6})_\d+_\d+\.h5(?: GeolocationAccuracyQA="([^"]+)")?'
)
FAVORABLE = {"Best", "Good"}
SOLAR_POINT = (44.92, 26.04)  # Fixed RH-30 pilot point, latitude then east longitude.
SOLAR_CLASSES = ("day", "night", "twilight")


def utc(value):
    stamp = dt.datetime.fromisoformat(value)
    return stamp.replace(tzinfo=dt.UTC) if stamp.tzinfo is None else stamp.astimezone(dt.UTC)


def utc_text(stamp):
    return stamp.isoformat().replace("+00:00", "Z")


def image_identity(row):
    image_id = row["image_id"]
    match = IMAGE_ID.fullmatch(image_id)
    if not match:
        raise ValueError(f"Unrecognized ECOSTRESS image ID {image_id!r}")
    acquired = utc(row["datetime_utc"])
    image_second = dt.datetime.strptime(match["time"], "%Y_%m_%d_%H%M%S").replace(tzinfo=dt.UTC)
    if acquired.replace(microsecond=0) != image_second:
        raise ValueError(f"Image ID and UTC acquisition second disagree for {image_id}")
    if row.get("timestamp_ms"):
        epoch = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
        ms_time = epoch + dt.timedelta(milliseconds=int(row["timestamp_ms"]))
        if ms_time.replace(microsecond=0) != image_second or (
            acquired.microsecond and ms_time != acquired
        ):
            raise ValueError(f"timestamp_ms disagrees with UTC acquisition for {image_id}")
        acquired = ms_time
    for field, expected in (("orbit_id", int(match["orbit"])), ("scene_id", int(match["scene"])),
                            ("tile_id", match["tile"])):
        supplied = row.get(field)
        if supplied and (int(supplied) if isinstance(expected, int) else supplied) != expected:
            raise ValueError(f"{field} disagrees with image ID {image_id}")
    return int(match["orbit"]), int(match["scene"]), match["tile"], acquired


def read_nasa_list(path, pattern, keys):
    records = defaultdict(list)
    with path.open(encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            match = pattern.fullmatch(line.strip())
            if not match:
                raise ValueError(f"{path.name}:{line_number}: unrecognized NASA list record")
            key = (int(match[1]), int(match[2]))
            if key not in keys:
                continue
            if pattern is OBSTRUCTION:
                records[key].append((utc(match[3]), match[5], match[6]))
            else:
                stamp = dt.datetime.strptime(match[3], "%Y%m%dT%H%M%S").replace(tzinfo=dt.UTC)
                records[key].append((stamp, match[4]))
    return records


def match_nasa(acquired, obstruction_records, geolocation_records):
    obstruction = [
        row for row in obstruction_records if abs((row[0] - acquired).total_seconds()) <= 1
    ]
    # NASA geolocation filenames have whole-second precision, unlike obstruction t1.
    geolocation = [row for row in geolocation_records if row[0] == acquired.replace(microsecond=0)]
    qa_flags = {flag for _, flag in geolocation if flag}
    obstruction_flags = {flag for _, _, flag in obstruction if flag}
    flags = qa_flags | obstruction_flags
    flag = next(iter(flags)) if len(flags) == 1 else ("conflict" if flags else "unknown")
    reported = any(value == "YES" for _, value, _ in obstruction)

    return {
        "geolocation_flag": flag,
        "geolocation_flags": sorted(flags),
        "geolocation_sources": [
            source for source, values in (
                ("geolocation_list", qa_flags), ("obstruction_list", obstruction_flags)
            ) if values
        ],
        "geolocation_match_count": len(geolocation),
        "geolocation_key_timestamp_mismatch": bool(geolocation_records and not geolocation),
        "geolocation_matched_timestamps": [utc_text(stamp) for stamp, _ in geolocation],
        "obstruction_status": "reported" if reported else "unknown",
        "obstruction_list_match": reported,
        "obstruction_match_count": len(obstruction),
        "obstruction_key_timestamp_mismatch": bool(obstruction_records and not obstruction),
        "obstruction_matched_timestamps": [utc_text(stamp) for stamp, _, _ in obstruction],
        "obstruction_list_values": sorted({value for _, value, _ in obstruction}),
    }


def solar_class(elevation):
    if elevation >= 0:
        return "day"
    if elevation <= -6:
        return "night"
    return "twilight"


def solar_elevation(acquired):
    """NOAA fractional-year solar approximation, without refraction."""
    lat, lon = SOLAR_POINT
    hour = acquired.hour + acquired.minute / 60 + (acquired.second + acquired.microsecond / 1e6) / 3600
    days = 366 if calendar.isleap(acquired.year) else 365
    gamma = math.tau / days * (acquired.timetuple().tm_yday - 1 + (hour - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                      - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    declination = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
                   - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
                   - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    angle = math.radians((hour * 60 + eqtime + 4 * lon) / 4 - 180)
    lat = math.radians(lat)
    sin_elevation = (math.sin(lat) * math.sin(declination)
                     + math.cos(lat) * math.cos(declination) * math.cos(angle))
    return math.degrees(math.asin(min(1, max(-1, sin_elevation))))
