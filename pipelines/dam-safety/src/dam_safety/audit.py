"""Audit: what a story would check first, plus the joins downstream work relies on.

All checks are informational (the pipeline does not gate on them): they describe
the State's records, they don't find bugs in ours. Key uniqueness and the column
contract are enforced earlier, in ``schema.validate``.

- **Risk flags** (jurisdictional dams): high-hazard dams under a storage
  restriction, and high- or significant-hazard active dams without an emergency
  action plan (EAP).
- **Harmonization:** NID coverage (``nidId`` -> ``nidFederalId``), WDIDs whose first
  two digits disagree with the row's ``waterDistrict``, malformed WDIDs, codes that
  don't resolve in the DWR reference lookups.
- **Design review:** projects whose ``damId`` is not in the dam inventory.
- **National Inventory of Dams (#146):** DWR's dams matched to the USACE NID's
  Colorado records, with name, location, height, storage, hazard and EAP
  disagreements (``dam_safety.nid``; row-level table ``nid_crosscheck.csv``).
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import reference

from dam_safety import config, fetch, nid

HIGH = "High"


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def _active_jd(dams: pd.DataFrame) -> pd.DataFrame:
    return dams[(dams["jurisdiction"] == "jurisdictional") & (dams["physicalStatus"] == "Active")]


def risk_flags(dams: pd.DataFrame) -> dict:
    jd = _active_jd(dams)
    restricted = jd[jd["currentRestrictions"].astype("string").str.upper() == "YES"]
    hs = jd[jd["hazardClass"].isin([HIGH, "Significant"])]
    no_eap = hs[hs["eap"].astype("string").fillna("") != "Yes"]
    return {
        "active_jurisdictional": len(jd),
        "hazard_class_counts": {str(k): int(v) for k, v in
                                jd["hazardClass"].fillna("(blank)").value_counts().items()},
        "restricted": len(restricted),
        "high_hazard_restricted": int((restricted["hazardClass"] == HIGH).sum()),
        "high_or_significant_without_eap": len(no_eap),
        "examples_high_hazard_restricted": list(
            restricted.loc[restricted["hazardClass"] == HIGH, "damId"].head(5)),
        "examples_without_eap": list(no_eap["damId"].head(5)),
    }


def harmonization(dams: pd.DataFrame, livestock: pd.DataFrame | None) -> dict:
    jd = dams[dams["jurisdiction"] == "jurisdictional"]
    wdid = dams["wdid"].astype("string").str.strip()
    has = (wdid.notna() & (wdid != "")).fillna(False).astype(bool)
    district = pd.to_numeric(wdid.map(lambda w: reference.water_district_of_wdid(w)
                                      if isinstance(w, str) and w else None),
                             errors="coerce").astype("Int64")
    malformed = has & district.isna()
    mismatch = (has & district.notna() & (district != dams["waterDistrict"])).fillna(False)
    known_wd = set(reference.load("waterdistrict")["waterDistrict"].dropna())
    out = {
        "jurisdictional": len(jd),
        "jurisdictional_with_nid": int(jd["nidFederalId"].notna().sum()),
        "dams_with_wdid": int(has.sum()),
        "wdid_malformed": list(dams.loc[malformed, "damId"].head(10)),
        "wdid_district_mismatch": int(mismatch.sum()),
        "examples_wdid_district_mismatch": list(dams.loc[mismatch, "damId"].head(5)),
        "dams_unknown_district": int((~dams["waterDistrict"].isin(known_wd)).sum()),
    }
    if livestock is not None:
        out["livestock_rows"] = len(livestock)
        out["livestock_unknown_district"] = int(
            (~livestock["waterDistrict"].isin(known_wd)).sum())
    return out


def design_review_checks(review: pd.DataFrame, dams: pd.DataFrame | None) -> dict:
    out = {"projects": len(review), "dams": int(review["damId"].nunique()),
           "by_project_type": {str(k): int(v) for k, v in
                               review["projectType"].value_counts().items()}}
    if dams is not None:
        missing = sorted(set(review["damId"]) - set(dams["damId"]))
        out["damId_not_in_inventory"] = missing
    return out


def summary(frames: dict[str, pd.DataFrame], snapshot_note: str = "") -> str:
    """Markdown report -> ``data/audit/summary-<ts>.md`` (also returned); JSON beside it."""
    dams = frames.get("dams")
    live = frames.get("livestock_erosion_dams")
    review = frames.get("design_review")
    report: dict = {}
    L = [f"# dam-safety audit — {_ts()}", "", "## Tables", "", "| table | rows |", "|---|--:|"]
    for name, df in frames.items():
        L.append(f"| `{name}` | {len(df):,} |")
    if dams is not None:
        report["risk"] = r = risk_flags(dams)
        report["harmonization"] = h = harmonization(dams, live)
        hazard = ", ".join(f"{k} {v:,}" for k, v in r["hazard_class_counts"].items())
        bad_wdid = ", ".join(map(str, h["wdid_malformed"]))
        L += ["", "## Jurisdictional dams (active)", "",
              (f"- Active jurisdictional dams: **{r['active_jurisdictional']:,}**; "
               f"by hazard class: {hazard}"),
              (f"- Under a storage restriction: **{r['restricted']}** "
               f"(high hazard: **{r['high_hazard_restricted']}**)"),
              (f"- High- or significant-hazard dams without an EAP on file: "
               f"**{r['high_or_significant_without_eap']}**"),
              "", "## Harmonization", "",
              (f"- Jurisdictional dams with a National Inventory of Dams id: "
               f"{h['jurisdictional_with_nid']:,} of {h['jurisdictional']:,}"),
              (f"- Dams with a WDID: {h['dams_with_wdid']:,}; WDID district disagrees with "
               f"`waterDistrict`: {h['wdid_district_mismatch']}; malformed WDIDs: "
               f"{len(h['wdid_malformed'])} ({bad_wdid})"),
              (f"- Dams whose `waterDistrict` is not in the DWR reference lookups: "
               f"{h['dams_unknown_district']}")]
    if review is not None:
        report["design_review"] = d = design_review_checks(review, dams)
        L += ["", "## Active design review", "",
              f"- Projects in today's window: **{d['projects']}** on {d['dams']} dams",
              "- " + ", ".join(f"{k}: {v}" for k, v in d["by_project_type"].items())]
        if "damId_not_in_inventory" in d:
            L.append(f"- Projects whose dam is not in the inventory: "
                     f"{len(d['damId_not_in_inventory'])}")
    nid_raw = nid.load_raw()
    if dams is not None and nid_raw is not None:
        table = nid.crosscheck(dams, nid_raw)
        nid.write_table(table)
        report["nid"] = s = nid.summarize(table)
        meta = fetch.read_manifest().get(str(nid.raw_path().relative_to(config.ORIGINAL)), {})
        L += nid.markdown(s, meta.get("nid_data_last_updated", ""))
    if snapshot_note:
        L += ["", f"- Snapshot: {snapshot_note}"]
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    (config.AUDIT / "audit.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    return text
