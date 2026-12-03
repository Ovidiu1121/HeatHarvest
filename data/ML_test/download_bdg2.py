"""Download the small set of BDG2 files used by the heat-demand experiment."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.request import urlopen


SOURCE_BASE = (
    "https://media.githubusercontent.com/media/"
    "buds-lab/building-data-genome-project-2/master/"
)
SOURCE_DIR = Path(__file__).resolve().parent / "source_data" / "bdg2"
FILES = {
    "metadata.csv": (
        "data/metadata/metadata.csv",
        272_024,
        "992d0b29f24f96ad4332bc4dbb534b7bdd7dd2689aad093f94e93068ecddca02",
    ),
    "hotwater_cleaned.csv": (
        "data/meters/cleaned/hotwater_cleaned.csv",
        24_362_948,
        "9714f1e803c88f7efe294480e8a32c61317e84edc65ad55ea7e9fc3282e80fce",
    ),
    "steam_cleaned.csv": (
        "data/meters/cleaned/steam_cleaned.csv",
        45_422_530,
        "ea5956c49ed1d6cc1b611a752b5a9dc3bcd4d45ddcd674e53b3c41661a6d3b9b",
    ),
}


def _digest(path: Path) -> tuple[int, str]:
    size = 0
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _download(filename: str, source_path: str, expected_size: int, expected_sha256: str) -> None:
    destination = SOURCE_DIR / filename
    if destination.exists():
        size, digest = _digest(destination)
        if size == expected_size and digest == expected_sha256:
            print(f"Already verified: {destination}")
            return
        raise ValueError(f"Existing dataset file failed checksum validation: {destination}")

    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        with urlopen(SOURCE_BASE + source_path, timeout=60) as response:
            with temporary.open("wb") as target:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    target.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
        actual_sha256 = digest.hexdigest()
        if size != expected_size or actual_sha256 != expected_sha256:
            raise ValueError(
                f"Downloaded {filename} failed verification: "
                f"size={size}, sha256={actual_sha256}"
            )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Downloaded and verified: {destination}")


def main() -> None:
    for filename, (source_path, size, sha256) in FILES.items():
        _download(filename, source_path, size, sha256)


if __name__ == "__main__":
    main()
