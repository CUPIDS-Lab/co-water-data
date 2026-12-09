"""Reconciliation against dated anchors (#38).

Values are real: the anchors come from Reclamation's UC reservoir data pages and
the "ours" values from the 2026-12-09 DWR and RISE pulls."""
import json

import pandas as pd

from reservoir import audit, config

ANCHORS = pd.DataFrame([
    # source, reservoir_id, date, expected_af (Reclamation), reference_url
    ("dwr_cdss", "DILRESCO", "2026-06-20", 204746.0,
     "https://www.usbr.gov/uc/water/hydrodata/reservoir_data/100002/csv/17.csv"),
    ("reclamation_rise", "blue-mesa", "2026-06-21", 309743.05,
     "https://www.usbr.gov/uc/water/hydrodata/reservoir_data/913/csv/17.csv"),
    ("reclamation_rise", "powell", "2026-06-21", 5674713.28,
     "https://www.usbr.gov/uc/water/hydrodata/reservoir_data/919/csv/17.csv"),
], columns=["source", "reservoir_id", "date", "expected_af", "reference_url"])

OURS = pd.DataFrame({
    "source": ["dwr_cdss", "dwr_cdss", "reclamation_rise", "reclamation_rise"],
    "reservoir_id": ["DILRESCO", "DILRESCO", "blue-mesa", "blue-mesa"],
    "datetime": ["2026-06-20", "2026-06-21", "2026-06-21", "2026-12-07"],
    "variable": ["storage_af"] * 4,
    "value": [204896.0625, 204801.0, 309743.0, 203273.0],
})


def _redirect(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "AUDIT", tmp_path / "audit")
    csv = tmp_path / "reservoir-storage.csv"
    OURS.to_csv(csv, index=False)
    return csv


def test_dated_anchor_compares_the_same_day(monkeypatch, tmp_path):
    csv = _redirect(monkeypatch, tmp_path)
    res = audit.reconcile(csv=csv, anchors=ANCHORS).set_index("reservoir_id")
    # DWR daily mean vs Reclamation end-of-day: +0.07 %, within 1 %
    assert res.loc["DILRESCO", "match"] and res.loc["DILRESCO", "got_af"] == 204896.0625
    assert res.loc["blue-mesa", "got_date"] == "2026-06-21"   # not the latest (Dec) value
    assert res.loc["blue-mesa", "match"]
    # Powell is absent from our CSV → a mismatch, never a silent pass
    assert not res.loc["powell", "match"] and pd.isna(res.loc["powell", "got_af"])
    written = json.loads((tmp_path / "audit" / audit.RECONCILE_JSON).read_text())
    assert [r["reservoir_id"] for r in written] == ["DILRESCO", "blue-mesa", "powell"]


def test_units_slip_is_caught(monkeypatch, tmp_path):
    """A value off by a units factor (acre-ft read as thousand acre-ft) fails."""
    csv = _redirect(monkeypatch, tmp_path)
    OURS.assign(value=OURS["value"] / 1000).to_csv(csv, index=False)
    res = audit.reconcile(csv=csv, anchors=ANCHORS.iloc[:2])
    assert not res["match"].any()


def test_committed_anchors_cover_both_sources():
    a = audit.load_anchors()
    per_source = a.groupby("source")["reservoir_id"].nunique()
    assert per_source["dwr_cdss"] >= 2 and per_source["reclamation_rise"] >= 2
    assert a["reference_url"].str.startswith("https://www.usbr.gov/").all()
    assert not a["reservoir_id"].str.contains("NOTREAL").any()


def test_adhoc_spot_check_uses_latest_and_its_own_file(monkeypatch, tmp_path):
    csv = _redirect(monkeypatch, tmp_path)
    res = audit.reconcile({("reclamation_rise", "blue-mesa"): 203272.59}, csv=csv)
    assert res["match"].all() and res["got_date"].iloc[0] == "2026-12-07"
    assert (tmp_path / "audit" / "reconcile-adhoc.json").exists()
    assert not (tmp_path / "audit" / audit.RECONCILE_JSON).exists()
