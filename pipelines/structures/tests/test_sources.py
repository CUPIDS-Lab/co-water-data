"""The request contract: endpoints, fields=, batching, date filters, no key in URLs."""
import datetime as dt

from dwr_structures import config, sources

CFG = config.load_sources_config()
BASE = "https://dwr.state.co.us/Rest/GET/api/v2/"


def test_structures_partitioned_by_division_or_district():
    reqs = sources.plan_structures(CFG)
    assert [r.params for r in reqs] == [{"division": d} for d in range(1, 8)]
    assert reqs[0].url.startswith(BASE + "structures/?format=json&division=1&fields=wdid,")
    by_district = sources.plan_structures(CFG, water_districts=[5, 4, 4])
    assert [r.name for r in by_district] == ["district-04", "district-05"]


def test_urls_name_their_fields_and_carry_no_key():
    reqs = (sources.plan_structures(CFG) + sources.plan_by_wdid("divrecyear", ["0404634"], CFG)
            + [sources.plan_stations(CFG)])
    for r in reqs:
        assert "apikey" not in r.url.lower() and "token" not in r.url.lower()
        assert "fields=" + ",".join(r.fields) in r.url
        assert "pageSize=50000" in r.url


def test_wdid_batches_are_sorted_deduplicated_and_bounded():
    wdids = [f"04{i:05d}" for i in range(120)] + ["0400001", " "]
    reqs = sources.plan_by_wdid("waterclasses", wdids, CFG)
    assert len(reqs) == 3 and [r.name for r in reqs] == ["batch-001", "batch-002", "batch-003"]
    assert reqs[0].params["wdid"].split(",")[:2] == ["0400000", "0400001"]
    assert sum(len(r.params["wdid"].split(",")) for r in reqs) == 120


def test_date_filters_use_each_endpoints_format():
    m = sources.plan_by_wdid("divrecmonth", ["0604655"], CFG, start=dt.date(2016, 10, 1))[0]
    assert "min-dataMeasDate=10/2016" in m.url and "max-dataMeasDate" not in m.url
    d = sources.plan_by_wdid("divrecday", ["0604655"], CFG, start=dt.date(2024, 6, 1),
                             end=dt.date(2024, 6, 5))[0]
    assert "min-dataMeasDate=06/01/2024" in d.url and "max-dataMeasDate=06/05/2024" in d.url
    t = sources.plan_telemetry(["ROBTUNCO", "MOFTUNCO"], dt.date(2023, 10, 1),
                               dt.date(2024, 9, 30), CFG)[0]
    assert "abbrev=MOFTUNCO,ROBTUNCO" in t.url and "parameter=DISCHRG" in t.url
    assert "startDate=10/01/2023" in t.url and "endDate=09/30/2024" in t.url


def test_paging_urls_and_paths():
    r = sources.plan_structures(CFG, divisions=[1])[0]
    assert r.page_url(1) == r.url and r.page_url(3).endswith("&pageIndex=3")
    assert r.page_path(2).name == "division-1-p002.json"


def test_water_years():
    assert sources.water_year(dt.date(2023, 10, 1)) == 2024
    assert sources.water_year(dt.date(2024, 9, 30)) == 2024
    assert sources.water_year_bounds(2024) == (dt.date(2023, 10, 1), dt.date(2024, 9, 30))
    assert sources.last_complete_water_year(dt.date(2026, 12, 9)) == 2026
