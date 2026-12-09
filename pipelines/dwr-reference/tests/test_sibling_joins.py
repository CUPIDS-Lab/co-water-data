"""The other pipelines' seeds join to the shared lookups (issue #94 "done when").

Each sibling pipeline's committed seed is checked against the DWR code lists: a
county name, water division, or water district that does not resolve fails here.
A seed missing from this checkout is skipped.
"""
from pathlib import Path

import pandas as pd
import pytest

from dwr_reference import lookups

PIPELINES = Path(__file__).resolve().parents[2]
SEEDS = {
    "climate-stations": "stations.csv",
    "reservoir-storage": "reservoirs.csv",
    "snowpack": "sites.csv",
    "streamflow": "sites.csv",
}


def _seed(pipeline: str) -> pd.DataFrame:
    path = PIPELINES / pipeline / "data" / "lookups" / SEEDS[pipeline]
    if not path.exists():
        pytest.skip(f"{pipeline} seed not in this checkout")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


@pytest.mark.parametrize("pipeline", sorted(SEEDS))
def test_county_names_resolve(pipeline):
    counties = set(lookups.load("county")["county"])
    seed = _seed(pipeline)
    names = {c.upper() for c in seed["county"] if c}
    assert names, f"{pipeline}: no county values to join"
    assert names - counties == set()


def test_climate_station_districts_resolve():
    seed = _seed("climate-stations")
    districts = lookups.load("waterdistrict")
    # blank or 0 = the station is not assigned to a district (documented in the dictionary)
    assigned = seed[~seed["water_district"].isin(["", "0"])].astype(
        {"division": int, "water_district": int})
    joined = assigned.merge(districts, left_on=["division", "water_district"],
                            right_on=["division", "waterDistrict"], how="left")
    assert joined["waterDistrictName"].notna().all()


def test_reservoir_districts_resolve():
    seed = _seed("reservoir-storage")
    dwr = seed[(seed["source"] == "dwr_cdss") & seed["basin"].str.isdigit()]
    known = set(lookups.load("waterdistrict")["waterDistrict"])
    assert set(dwr["basin"].astype(int)) <= known
    # a numeric WDID-style id agrees with the district it is filed under
    for rid, basin in zip(dwr["reservoir_id"], dwr["basin"]):
        wd = lookups.water_district_of_wdid(rid)
        assert wd is None or wd == int(basin), rid
