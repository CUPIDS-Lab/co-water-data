"""Audit: what was archived, what each year covers, and what was left unread.

All checks are informational; column and key failures stop a table earlier, in
``schema.validate``.

- **Archive:** each zip's size, ``Last-Modified``, sha256 prefix, mapped years and
  parcel rows; zips whose sha256 changed since the latest committed snapshot.
- **Coverage:** water districts mapped (at least 1,000 acres) per archive-year. A
  year that maps fewer districts than the archive's fullest year and holds less
  than 60% of its largest acreage is flagged partial: its acreage is not a basin
  total (Division 2 maps all of its districts only in its anchor years).
- **Consistency:** rows whose ``CAL_YEAR`` attribute disagrees with the layer's year;
  division and water-district codes missing from the DWR reference lookups.
- **Divisions 4-7 (DWR REST, #161):** districts pulled, rows and years per division,
  fetch errors, and the parcel-by-parcel cross-check of the REST rows against the
  geodatabase parcels (see ``parcel_uses.crosscheck``): District 3 against Division 1's
  geodatabase, and each of Divisions 4-7 against its own (District 47's in Division 6),
  in the years both sides map.
- **Personal information:** fields the zips hold that rule 2 drops (``WELL_NAME`` on
  well layers, the free-text ``COMMENTS``), with the number of layers carrying each. None of them is read. The
  parcel ids ``PARCEL_ID`` and ``MASTER_ID`` are read and published (#103).
"""
from __future__ import annotations

import datetime as _dt
import json

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import reference

from irrigated_lands import config, fetch, parcel_uses


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


#: A water district counts as mapped in a year when it holds at least this many acres,
#: so a few stray parcels across a boundary (Republican, district 64) don't count.
MIN_DISTRICT_ACRES = 1000.0
#: A year is flagged partial when it maps fewer districts than the region's fullest
#: year AND holds less than this share of the region's largest acreage. Both, because
#: irrigation really does end in whole districts (Division 1's 2020 maps 10 of 13,
#: with 68% of its 1976 acres), while Division 2's sub-basin years hold 27-45%.
PARTIAL_SHARE = 0.6


def coverage(parcels: pd.DataFrame) -> pd.DataFrame:
    """Districts mapped, parcels and acres per region-year, with a ``partial`` flag."""
    by_wd = parcels.groupby(["region", "cal_year", "water_district"])["acres"].sum()
    mapped = (by_wd[by_wd >= MIN_DISTRICT_ACRES].reset_index()
              .groupby(["region", "cal_year"]).size().rename("districts"))
    g = (parcels.groupby(["region", "cal_year"])
         .agg(parcels=("acres", "size"), acres=("acres", "sum")).reset_index()
         .merge(mapped.reset_index(), on=["region", "cal_year"], how="left"))
    g["districts"] = g["districts"].fillna(0).astype(int)
    by_region = g.groupby("region")
    g["partial"] = ((g["districts"] < by_region["districts"].transform("max"))
                    & (g["acres"] < PARTIAL_SHARE * by_region["acres"].transform("max")))
    g["acres"] = g["acres"].round(0)
    return g


def consistency(parcels: pd.DataFrame) -> dict:
    yr = parcels["source_cal_year"]
    known_div = set(reference.load("waterdivision")["division"].dropna().astype(int))
    known_wd = set(reference.load("waterdistrict")["waterDistrict"].dropna().astype(int))
    div, wd = parcels["division"], parcels["water_district"]
    return {
        "cal_year_disagrees": int((yr.isna() | (yr != parcels["cal_year"])).sum()),
        "division_unknown": int((div.isna() | ~div.isin(known_div)).sum()),
        "water_district_unknown": int((wd.isna() | ~wd.isin(known_wd)).sum()),
    }


def rest_section(frames: dict[str, pd.DataFrame], report: dict) -> list[str]:
    """The Divisions 4-7 section: pull coverage, errors and the cross-check."""
    L = ["", "## Divisions 4-7 (DWR REST `structures/parcelusets`)", ""]
    manifest = parcel_uses.read_manifest()
    errs_path = config.AUDIT / "fetch_errors_rest.json"
    errors = json.loads(errs_path.read_text()) if errs_path.exists() else []
    report["rest_fetch_errors"] = errors
    uses = frames.get("parcel_uses")
    if uses is None:
        L.append("`parcel_uses` was not built (see `extraction_errors.json`)"
                 + (f"; fetch errors: {', '.join(e['name'] for e in errors)}" if errors else "."))
        return L
    pulled = [m for m in manifest.values() if m["purpose"] == "publish"]
    empty = sorted({m["water_district"] for m in pulled if not m["file"]})
    L += ["| division | districts with rows | rows | years | acres prorated, latest year |",
          "|--:|--:|--:|---|--:|"]
    rows = []
    for div, g in uses.groupby("division"):
        years = sorted(g["cal_year"].dropna().astype(int).unique())
        last = g[g["cal_year"] == years[-1]]["acres_prorated"].sum() if years else 0
        rows.append({"division": int(div), "districts": int(g["water_district"].nunique()),
                     "rows": len(g), "years": years, "latest_acres": round(float(last))})
        L.append(f"| {int(div)} | {g['water_district'].nunique()} | {len(g):,} | "
                 f"{', '.join(map(str, years))} | {last:,.0f} ({years[-1] if years else ''}) |")
    report["rest_divisions"] = rows
    no_acres = parcel_uses.without_acres(parcel_uses.load())
    report["rest_rows_without_acres"] = [
        {"water_district": int(r["water_district"]), "wdid": r["wdid"],
         "cal_year": int(r["calYear"]), "parcel_id": r["parcelId"], "modified": r["modified"]}
        for _, r in no_acres.iterrows()]
    L += ["", (f"Rows DWR serves with no acres, left out of `parcel_uses`: {len(no_acres):,}"
               + (" (" + "; ".join(f"district {int(r['water_district'])}, ditch {r['wdid']}, "
                                   f"{int(r['calYear'])}, parcel {r['parcelId']}"
                                   for _, r in no_acres.head(10).iterrows())
                  + ("; ..." if len(no_acres) > 10 else "") + ")" if len(no_acres) else "")
               + ".")]
    undated = uses[uses["cal_year"] == 0]
    report["rest_cal_year_0"] = {"rows": len(undated),
                                 "acres_prorated": round(float(undated["acres_prorated"].sum()), 1)}
    L += ["", f"Districts with zero records (HTTP 404): {', '.join(map(str, empty)) or 'none'}.",
          "", (f"`cal_year` 0 (DWR's value for an undated parcel set, not a year): "
               f"{len(undated):,} rows, {undated['acres_prorated'].sum():,.0f} acres prorated "
               "(counted in the table above).")]
    if "irrigated_parcels" in frames:
        try:
            x = parcel_uses.crosscheck(frames["irrigated_parcels"], parcel_uses.load("crosscheck"))
        except parcel_uses.MissingDistricts as err:
            x = {"compared": 0, "error": str(err)}
        report["rest_crosscheck"] = x
        if x.get("compared"):
            L += ["", (f"Cross-check (districts {', '.join(x['districts'])}), parcel by "
                       f"parcel on ditch WDID, year and parcel ID: {x['agree']:,} of "
                       f"{x['compared']:,} matched rows agree within "
                       f"{parcel_uses.CROSSCHECK_TOLERANCE:.1%}; {x['only_in_gis']:,} only in "
                       f"the geodatabase, {x['only_in_rest']:,} only in REST.")]
        else:
            L += ["", "Cross-check: nothing to compare" + (f" ({x['error']})" if "error" in x
                                                          else ".")]
        L += division_crosscheck(frames["irrigated_parcels"], parcel_uses.load(), report)
    return L


def division_crosscheck(parcels: pd.DataFrame, rest_raw: pd.DataFrame,
                        report: dict) -> list[str]:
    """Each REST division against its geodatabase, parcel by parcel (#161)."""
    xs = parcel_uses.crosscheck_divisions(parcels, rest_raw)
    report["rest_crosscheck_divisions"] = xs
    L = ["", "### REST against the Divisions 4-7 geodatabases", "",
         ("Parcel by parcel on ditch WDID, year and parcel ID, in the years both map; "
          f"agreement within {parcel_uses.CROSSCHECK_TOLERANCE:.1%} on total and "
          "prorated acres. REST `calYear` 0 rows are matched on ditch and parcel ID to "
          "geodatabase parcels whose `CAL_YEAR` attribute is 0."), "",
         ("| division | years compared | rows compared | agree | only in geodatabase "
          "| only in REST | REST years not in the geodatabase | REST year 0 matched |"),
         "|--:|---|--:|--:|--:|--:|---|--:|"]
    for div, x in xs.items():
        if not x.get("compared") and not x.get("rest_cal_year_0"):
            L.append(f"| {div} | none | 0 | 0 | | | | |")
            continue
        L.append(f"| {div} | {', '.join(map(str, x['years'])) or 'none'} | "
                 f"{x['compared']:,} | {x['agree']:,} | {x['only_in_gis']:,} | "
                 f"{x['only_in_rest']:,} | {', '.join(map(str, x['years_only_in_rest']))} | "
                 f"{x['rest_cal_year_0_matched']:,} of {x['rest_cal_year_0']:,} |")
    return L


def summary(frames: dict[str, pd.DataFrame], *, changed: list[str] | None = None,
            snapshot_note: str = "") -> str:
    report: dict = {}
    L = ["# Irrigated lands: refresh audit", "",
         f"Run: {_dt.datetime.now(_dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}", "",
         "## Archive", "",
         "| archive | MB | Last-Modified | sha256 | years | layers | parcel rows |",
         "|---|--:|---|---|---|--:|--:|"]
    arch = frames.get("gis_archive", pd.DataFrame())
    for r in arch.itertuples():
        n_layers = len(r.layers.split(";")) if isinstance(r.layers, str) and r.layers else 0
        years = (f"{r.first_year}–{r.last_year}" if pd.notna(r.first_year) else "")
        L.append(f"| `{r.archive}` | {int(r.bytes) / 1e6:,.1f} | {r.last_modified} "
                 f"| `{r.sha256[:12]}…` | {years} | {n_layers} | {int(r.parcel_rows):,} |")
    if changed is not None:
        report["changed_since_last_snapshot"] = changed
        L += ["", "Changed since the latest committed snapshot: "
              + (", ".join(f"`{c}`" for c in changed) if changed else "none")]
    if "irrigated_parcels" in frames:
        parcels = frames["irrigated_parcels"]
        cov = coverage(parcels)
        partial = cov[cov["partial"]]
        report["coverage"] = cov.to_dict("records")
        report["consistency"] = c = consistency(parcels)
        L += ["", "## Coverage", "",
              "| region | years | full-coverage years | partial years (districts mapped) |",
              "|---|--:|--:|---|"]
        for region, g in cov.groupby("region"):
            part = g[g["partial"]]
            L.append(f"| `{region}` | {len(g)} | {len(g) - len(part)} | "
                     + ", ".join(f"{y} ({d})" for y, d in zip(part["cal_year"],
                                                              part["districts"], strict=True))
                     + " |")
        L += ["", (f"{len(partial)} region-years map fewer water districts than their "
                   "region's fullest year; their acreage is not a basin total."),
              "", "## Consistency", "",
              f"- `CAL_YEAR` attribute disagrees with the layer's year: {c['cal_year_disagrees']}",
              f"- Division missing or not in the DWR reference: {c['division_unknown']}",
              (f"- Water district missing or not in the DWR reference: "
               f"{c['water_district_unknown']}")]
    L += rest_section(frames, report)
    not_read: dict[str, int] = {}
    for m in fetch.read_manifest().values():
        for field, layers in m.get("fields_not_read", {}).items():
            not_read[field] = not_read.get(field, 0) + len(layers)
    report["fields_not_read"] = not_read
    L += ["", "## Personal information", "",
          "Fields in the zips that rule 2 drops (never read; layers carrying each): "
          + (", ".join(f"`{f}` ({n})" for f, n in sorted(not_read.items())) or "none")]
    if snapshot_note:
        L += ["", f"- Snapshot: {snapshot_note}"]
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    (config.AUDIT / "audit.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    return text
