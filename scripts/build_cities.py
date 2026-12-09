#!/usr/bin/env python3
"""Build the city list the place fields search without asking the server.

    python3 -I scripts/build_cities.py <cities15000.zip> <admin1CodesASCII.txt>

Both files come from https://download.geonames.org/export/dump/ (GeoNames,
CC BY 4.0). They are not kept in the repository; only the list made from them
is: every city of 15,000 people or more in the United States, Canada and
Mexico, largest first, in ``frontend/src/data/cities.json``.

The list is three arrays, to keep it small:

- ``regions``: "State, Country" for each state or province.
- ``codes``: its postal abbreviation where there is one ("IL", "ON"), else "".
- ``cities``: ``[name, region index, latitude, longitude]``, largest first.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "frontend" / "src" / "data" / "cities.json"
COUNTRIES = {"US": "United States", "CA": "Canada", "MX": "Mexico"}
# GeoNames numbers Canada's provinces. US states already use their postal code.
CANADA_POSTAL = {
    "01": "AB",
    "02": "BC",
    "03": "MB",
    "04": "NB",
    "05": "NL",
    "07": "NS",
    "08": "ON",
    "09": "PE",
    "10": "QC",
    "11": "SK",
    "12": "YT",
    "13": "NT",
    "14": "NU",
}
# Names GeoNames writes in a way that reads badly after a city's own name.
REGION_NAMES = {"US.DC": "District of Columbia", "MX.09": "CDMX"}
# Columns of the GeoNames "geoname" table that are used here.
NAME, LAT, LON, COUNTRY, ADMIN1, POPULATION = 1, 4, 5, 8, 10, 14


def region_names(path: Path) -> dict[str, str]:
    """Return the name of every state and province, keyed as GeoNames does ("US.IL")."""
    names = {}
    with path.open(encoding="utf-8", newline="") as lines:
        for row in csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE):
            if row and row[0].split(".")[0] in COUNTRIES:
                names[row[0]] = REGION_NAMES.get(row[0], row[1])
    return names


def build(cities_zip: Path, admin1: Path) -> dict:
    names = region_names(admin1)
    with zipfile.ZipFile(cities_zip) as archive:
        text = archive.read("cities15000.txt").decode("utf-8")

    found = []
    for row in csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(row) <= POPULATION or row[COUNTRY] not in COUNTRIES:
            continue
        key = f"{row[COUNTRY]}.{row[ADMIN1]}"
        if key not in names:
            continue
        found.append((int(row[POPULATION] or 0), row[NAME].strip(), key, row[LAT], row[LON]))
    # Largest first; the name settles ties so the file is the same on every run.
    found.sort(key=lambda city: (-city[0], city[1], city[2]))

    regions: list[str] = []
    codes: list[str] = []
    index: dict[str, int] = {}
    cities = []
    seen: set[tuple[str, str]] = set()
    for _, name, key, lat, lon in found:
        # Two places of one name in one state would be told apart by nothing on screen.
        if not name or (name, key) in seen:
            continue
        seen.add((name, key))
        if key not in index:
            country, admin = key.split(".")
            index[key] = len(regions)
            regions.append(f"{names[key]}, {COUNTRIES[country]}")
            postal = {"US": admin, "CA": CANADA_POSTAL.get(admin, "")}
            codes.append(postal.get(country, ""))
        cities.append([name, index[key], round(float(lat), 4), round(float(lon), 4)])
    return {"regions": regions, "codes": codes, "cities": cities}


def as_text(data: dict) -> str:
    """Return the list as compact JSON with one city to a line, so a change to it can be read."""

    def compact(value) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    cities = ",\n".join(compact(city) for city in data["cities"])
    return (
        f'{{"regions":{compact(data["regions"])},\n'
        f'"codes":{compact(data["codes"])},\n'
        f'"cities":[\n{cities}\n]}}\n'
    )


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    data = build(Path(sys.argv[1]), Path(sys.argv[2]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(as_text(data))
    print(f"{len(data['cities'])} cities in {len(data['regions'])} states and provinces")
    print(f"{OUT.stat().st_size / 1024:.0f} KB written to {OUT.relative_to(OUT.parents[3])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
