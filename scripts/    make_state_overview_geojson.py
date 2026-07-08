import json
import sys
from pathlib import Path
from collections import Counter

import geopandas as gpd


# Census cartographic boundary shapefile for U.S. states.
# This is inside code because geopandas can read zipped shapefiles directly.
CENSUS_STATES_URL = (
    "https://www2.census.gov/geo/tiger/GENZ2023/shp/"
    "cb_2023_us_state_500k.zip"
)

# Exclude territories if you only want the 50 states + DC.
# Remove "DC" here if you want DC included visually.
EXCLUDE_STATE_ABBRS = {
    "AS", "GU", "MP", "PR", "VI"
}


def normalize_state(value):
    if value is None:
        return None
    return str(value).strip().upper()


def load_sign_counts(sign_geojson_path):
    with open(sign_geojson_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    counts = Counter()

    for feature in data.get("features", []):
        props = feature.get("properties", {}) or {}

        # Your CSV/GeoJSON handoff mentioned a `state` column.
        # This supports either abbreviations like "TX" or full names like "Texas".
        state = (
            props.get("state")
            or props.get("state_abbr")
            or props.get("STATE")
            or props.get("State")
        )

        if state:
            counts[normalize_state(state)] += 1

    return counts


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: python make_state_overview_geojson.py "
            "input_signs.geojson output_state_overview.geojson"
        )
        sys.exit(1)

    sign_geojson_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    sign_counts = load_sign_counts(sign_geojson_path)

    # Read U.S. state boundaries.
    states = gpd.read_file(CENSUS_STATES_URL)

    # Census fields usually include:
    # NAME = state name, STUSPS = postal abbreviation
    states["state_name"] = states["NAME"]
    states["state_abbr"] = states["STUSPS"]

    states = states[~states["state_abbr"].isin(EXCLUDE_STATE_ABBRS)].copy()

    # Match either abbreviation or full state name from your sign GeoJSON.
    def get_board_count(row):
        abbr = normalize_state(row["state_abbr"])
        name = normalize_state(row["state_name"])
        return int(sign_counts.get(abbr, 0) + sign_counts.get(name, 0))

    states["board_count"] = states.apply(get_board_count, axis=1)

    def inventory_strength(count):
        if count <= 0:
            return "none"
        if count < 100:
            return "low"
        if count < 500:
            return "medium"
        return "high"

    states["inventory_strength"] = states["board_count"].apply(inventory_strength)
    states["has_inventory"] = states["board_count"] > 0

    # Keep only useful fields for Mapbox.
    output = states[
        [
            "state_name",
            "state_abbr",
            "board_count",
            "inventory_strength",
            "has_inventory",
            "geometry",
        ]
    ].copy()

    # Ensure WGS84 lon/lat for Mapbox.
    output = output.to_crs("EPSG:4326")

    output.to_file(output_path, driver="GeoJSON")

    print(f"Created {output_path}")
    print(f"States with inventory: {int(output['has_inventory'].sum())}")
    print(f"Total signs counted: {int(output['board_count'].sum())}")


if __name__ == "__main__":
    main()