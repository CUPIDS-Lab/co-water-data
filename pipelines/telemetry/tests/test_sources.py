"""Request planning: offline, from sources.yaml and the committed seed."""
import datetime as dt
from itertools import pairwise
from urllib.parse import parse_qs, urlparse

import pandas as pd

from dwr_telemetry import pipeline, sources


def _q(req):
    return {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}


def test_inventory_is_one_request_with_person_free_fields():
    req = sources.plan_inventory()
    q = _q(req)
    assert req.url.startswith("https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/"
                              "telemetrystationdatatypes/?")
    assert q["pageSize"] == "50000" and "parameterUnit" in q["fields"].split(",")


def test_daily_batches_stations_and_takes_the_union_of_parameters():
    series = pd.DataFrame({"abbrev": [f"S{i:03d}" for i in range(120)] + ["S000"],
                           "parameter": ["GAGE_HT"] * 120 + ["PRECIP"]})
    reqs = sources.plan_daily(series, dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert [r.name for r in reqs] == ["batch-001", "batch-002", "batch-003"]
    q = _q(reqs[0])
    assert len(q["abbrev"].split(",")) == 50
    assert q["parameter"] == "GAGE_HT,PRECIP"
    assert (q["startDate"], q["endDate"]) == ("11/01/2026", "11/30/2026")
    assert _q(reqs[1])["parameter"] == "GAGE_HT"


def test_archive_asks_for_no_staff_initials_or_remarks():
    reqs = sources.plan_archive()
    assert [r.endpoint for r in reqs] == list(sources.ARCHIVE_ENDPOINTS)
    flat = {c for r in reqs for c in r.fields}
    assert not {"measMadeBy", "measRemarks"} & flat


def test_water_year_and_default_windows():
    assert sources.water_year(dt.date(2026, 10, 1)) == 2027
    assert sources.water_year(dt.date(2026, 9, 30)) == 2026
    today = dt.date(2026, 12, 9)
    assert pipeline.window(None, None, keyed=True, today=today) == (dt.date(2025, 10, 1), today)
    assert pipeline.window(None, None, keyed=False, today=today) == (dt.date(2026, 11, 10), today)
    assert pipeline.window(dt.date(2026, 1, 1), None, keyed=False, today=today)[0] == \
        dt.date(2026, 1, 1)


def test_backfill_walks_each_batch_from_its_por_start_in_water_year_windows():
    """#153: windows never overlap, start at the batch's earliest series, end at ``end``."""
    series = pd.DataFrame({"abbrev": [f"S{i:03d}" for i in range(60)],
                           "parameter": ["GAGE_HT"] * 60,
                           "parameterPorStart": ["2024-06-15"] + ["2025-01-01"] * 49
                                                + ["1986-03-02"] + ["2020-01-01"] * 9})
    reqs = sources.plan_backfill(series, dt.date(2026, 12, 9), years=5)
    first = [r for r in reqs if r.name.startswith("backfill-001")]
    assert [(_q(r)["startDate"], _q(r)["endDate"]) for r in first] == [
        ("06/15/2024", "12/09/2026")]
    second = [(_q(r)["startDate"], _q(r)["endDate"]) for r in reqs
              if r.name.startswith("backfill-002")]
    assert second[0] == ("03/02/1986", "09/30/1990") and second[-1][1] == "12/09/2026"
    assert all(a[1][:5] == "09/30" and b[0][:5] == "10/01" for a, b in pairwise(second))
    assert len(second) == 9 and _q(reqs[-1])["abbrev"].count(",") == 9
    floored = sources.plan_backfill(series, dt.date(2026, 12, 9), years=5,
                                    since=dt.date(2015, 1, 1))
    assert _q(next(r for r in floored if r.name.startswith("backfill-002")))["startDate"] == \
        "01/01/2015"
