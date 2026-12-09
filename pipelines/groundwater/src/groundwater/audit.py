"""Audit: raw profile and a Markdown summary of the four published tables.

The summary carries the personal-information checks (``GOVERNANCE.md`` rule 3):
rows outside the monitoring-network exception with more than 0.01° precision
(must be 0), and the number of 0.01-degree cells holding exactly one rounded well,
the residual re-identification exposure a reviewer reads before a release.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import personal_info

from groundwater import config, usgs


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if pd.isna(v):
                cells.append("")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(f"{v:,.0f}")
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def _counts(series: pd.Series, top: int = 15) -> pd.DataFrame:
    vc = series.astype("string").fillna("(blank)").value_counts().head(top)
    return pd.DataFrame({series.name: vc.index.astype(str), "rows": vc.values})


def privacy_lines(df: pd.DataFrame, exempt: pd.Series | None, label: str) -> list[str]:
    over = personal_info.over_precise_rows(df, exempt=exempt)
    rounded = df if exempt is None else df[~exempt.astype(bool)]
    lonely = personal_info.single_well_cells(rounded, id_column="wellId")
    kept = 0 if exempt is None else int(exempt.sum())
    return [(f"- {label}: {len(df):,} wells; {kept:,} keep full precision (monitoring network), "
             f"{len(rounded):,} rounded to {personal_info.PRECISION_DEG}°"),
            f"  - rows outside the exception with more precision: **{len(over)}** (must be 0)",
            f"  - **cells holding exactly one rounded well: {lonely:,}**"]


def summarize(tables: dict[str, pd.DataFrame]) -> str:
    w, lv, lw, pk = (tables[t] for t in ("wells", "levels", "log_wells", "picks"))
    now = _dt.datetime.now(_dt.UTC)
    L = [f"# Groundwater audit — {now:%Y-%m-%dT%H:%MZ}", "",
         (f"- Water-level wells: **{len(w):,}** · measurements: **{len(lv):,}** "
          f"({lv['wellId'].nunique() if len(lv) else 0:,} wells) · "
          f"geophysical-log wells: **{len(lw):,}** · log picks: **{len(pk):,}**"), ""]
    L += ["## Personal information (GOVERNANCE.md rule 3)", ""]
    L += privacy_lines(w, w["monitoring_network"], "Water-level wells")
    if len(w):
        L.append("  - rounded wells carrying a 15-digit `usgsSiteId`, which encodes latitude and "
                 "longitude to the second: "
                 f"**{usgs.encodes_location(w.loc[~w['monitoring_network'], 'usgsSiteId']):,}**")
    L += privacy_lines(lw, None, "Geophysical-log wells")
    L.append("")
    if len(lv):
        dates = pd.to_datetime(lv["measurementDate"], errors="coerce")
        orphan = ~lv["wellId"].isin(w["wellId"]) if len(w) else pd.Series(True, index=lv.index)
        L += ["## Water levels", "",
              f"- Measurement dates: {dates.min():%Y-%m-%d} to {dates.max():%Y-%m-%d}",
              f"- Measurements whose well is not in `wells.csv`: {int(orphan.sum()):,}",
              ("- Negative depth below land surface (flowing/artesian or bad value): "
               f"{int((lv['depthWaterBelowLandSurface'] < 0).sum()):,}"), ""]
    if len(w):
        L += ["## Wells by division", "", _md_table(_counts(w["division"])), "",
              "## Data source (top 15)", "", _md_table(_counts(w["dataSource"])), "",
              "## Monitoring networks (publicationName)", "",
              _md_table(_counts(w["publicationName"])), "",
              ("- Wells with a USGS site id (cross-walk to USGS groundwater): "
               f"{int(w['usgsSiteId'].notna().sum()):,}"),
              ("- Wells with a permit receipt (join to well-permits): "
               f"{int(w['receipt'].notna().sum()):,}"), ""]
    xw = tables.get("usgs_crosswalk")
    if xw is not None:
        sp = usgs.compare_spans(w, xw)
        L += ["## USGS cross-walk (usgs-crosswalk.csv)", "",
              (f"- USGS site ids carried by wells: {len(xw):,} ({sp['wells_with_usgs_id']:,} wells); "
               f"USGS lists {int(xw['usgs_found'].sum()):,}; "
               f"with a USGS depth-to-water (72019) record: {int(xw['usgs_levels_end'].notna().sum()):,}"),
              (f"- Of {sp['wells_usgs_levels']:,} wells with a USGS record: USGS's starts before DWR's "
               f"`porStart` for {sp['usgs_starts_earlier']:,}, ends after DWR's `porEnd` for "
               f"{sp['usgs_ends_later']:,}; DWR's runs past USGS's for {sp['dwr_ends_later']:,}"),
              "", _md_table(_counts(xw["usgs_site_type_code"].rename("usgs_site_type_code"))), ""]
    if len(lw):
        L += ["## Geophysical logs by type", "", _md_table(_counts(lw["logType"])), ""]
    return "\n".join(L) + "\n"


def write_report(text: str, name: str) -> Path:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    out = config.AUDIT / name
    out.write_text(text)
    return out
