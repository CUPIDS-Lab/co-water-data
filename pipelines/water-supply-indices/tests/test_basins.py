"""The SWSI basin crosswalk joins to DWR divisions and to the snowpack seed (#78)."""
from pathlib import Path

import pandas as pd
from co_pipeline_core import reference

from water_supply_indices import clean

SNOWPACK_SITES = Path(__file__).resolve().parents[2] / "snowpack" / "data" / "lookups" / "sites.csv"


def test_basins_cover_the_seven_divisions_and_the_snowpack_basins():
    b = clean.basins()
    assert sorted(b["division"]) == sorted(reference.load("waterdivision")["division"].tolist())
    named = {s for cell in b["snowpack_basins"] for s in cell.split(";")}
    snow = set(pd.read_csv(SNOWPACK_SITES, dtype=str)["basin"].dropna())
    assert named == snow      # every snowpack basin maps to exactly one SWSI basin
