"""Audit reports: raw profile, processed summary, count reconciliation.

- :func:`reconcile_counts` explains the gap between the DWR REST division totals
  and the Socrata mirror ``wumm-7awb`` (issue #99 asked for this before choosing a
  source). It works from per-division counts only, so it fetches no permit rows.
- :func:`summarize` profiles the published tables, including the
  personal-information checks: how many 0.01-degree cells hold exactly one well
  (``GOVERNANCE.md`` rule 3, residual risk) and that no coordinate is more precise
  than 0.01 degree.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import personal_info

from well_permits import config

# Colorado's bounding box, a little padded: coordinates outside it are DWR errors.
CO_LAT = (36.9, 41.1)
CO_LON = (-109.1, -102.0)


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def rest_counts(payloads: dict) -> dict[int, int]:
    """``{division: rows}`` from the saved one-row REST responses (``PageCount`` of a
    ``pageSize=1`` query is the row count)."""
    return {int(div): int(p["PageCount"]) for div, p in payloads.items()
            if isinstance(p, dict) and "PageCount" in p}


def socrata_counts(rows: list[dict]) -> dict[int | None, int]:
    """``{division or None: rows}`` from the Socrata ``$group=div`` response."""
    out: dict[int | None, int] = {}
    for r in rows:
        div = r.get("div")
        out[int(div) if div not in (None, "") else None] = int(r["count"])
    return out


def reconcile_counts(rest: dict[int, int], soc: dict[int | None, int],
                     fetched: dict[int | None, int] | None = None) -> pd.DataFrame:
    """One row per division (plus "none" for Socrata rows with no division): REST and
    Socrata counts and their difference, and, when a snapshot was fetched, the raw
    rows actually received per division (``fetched``; key ``None`` = no division) so
    an incomplete pull shows."""
    divs = sorted(set(rest) | {d for d in soc if d is not None})
    rows = []
    for d in divs:
        row = {"division": str(d), "rest": rest.get(d), "socrata": soc.get(d)}
        if fetched is not None:
            row["fetched"] = fetched.get(d, 0)
        rows.append(row)
    if None in soc or (fetched is not None and None in fetched):
        row = {"division": "none", "rest": None, "socrata": soc.get(None)}
        if fetched is not None:
            row["fetched"] = fetched.get(None, 0)
        rows.append(row)
    df = pd.DataFrame(rows)
    df["socrata_minus_rest"] = df["socrata"].fillna(0) - df["rest"].fillna(0)
    total = {"division": "total", "rest": df["rest"].sum(), "socrata": df["socrata"].sum(),
             "socrata_minus_rest": df["socrata_minus_rest"].sum()}
    if fetched is not None:
        total["fetched"] = df["fetched"].sum()
    return pd.concat([df, pd.DataFrame([total])], ignore_index=True)


def reconcile_markdown(table: pd.DataFrame) -> str:
    t = table.set_index("division")
    gap = int(t.loc["total", "socrata_minus_rest"])
    no_div = int(t.loc["none", "socrata"]) if "none" in t.index else 0
    within = gap - no_div
    lines = ["## Count reconciliation: DWR REST vs the Socrata mirror `wumm-7awb`", "",
             _md_table(table), "",
             f"- Socrata has **{gap:+,}** rows against the REST division totals.",
             (f"- **{no_div:,}** Socrata rows have no water division. REST has such rows "
              "too, but a REST query by division can't return them; the snapshot is "
              "partitioned by receipt number instead, so it does."),
             (f"- Within divisions the difference is **{within:+,}** (a negative number "
              "means REST has rows Socrata lacks: records added or changed since the "
              "mirror's last refresh).")]
    if "fetched" in table.columns:
        short = table[(table["division"].str.isdigit()) & (table["fetched"] < table["rest"])]
        if len(short):
            lines.append(f"- ⚠️ Divisions where the snapshot holds fewer raw rows than REST "
                         f"reports: {', '.join(short['division'])}. The pull is incomplete "
                         "(daily limit?) — see `fetch_errors.json`.")
    return "\n".join(lines) + "\n"


def load_counts(counts_dir: Path) -> tuple[dict[int, int], dict[int | None, int]]:
    counts_dir = Path(counts_dir)
    rest_p = counts_dir / "dwr_wellpermit_counts.json"
    soc_p = counts_dir / "socrata_wumm_counts.json"
    rest = rest_counts(json.loads(rest_p.read_text())) if rest_p.exists() else {}
    soc = socrata_counts(json.loads(soc_p.read_text())) if soc_p.exists() else {}
    return rest, soc


def latest_counts_dir() -> Path | None:
    root = config.ORIGINAL / "counts"
    dirs = sorted(p for p in root.glob("????-??-??") if p.is_dir()) if root.exists() else []
    return dirs[-1] if dirs else None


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
    vc = series.fillna("(blank)").value_counts().head(top)
    return pd.DataFrame({series.name: vc.index.astype(str), "rows": vc.values})


def summarize(tables: dict[str, pd.DataFrame], *, raw_permit_rows: int | None = None) -> str:
    """Markdown profile of the published tables (also the CI job summary)."""
    p = tables["permits"]
    L = [f"# Well-permits snapshot audit — {_dt.datetime.now(_dt.UTC):%Y-%m-%dT%H:%MZ}",
         ""]
    snap = sorted(set(p["snapshot_date"])) if len(p) else []
    L += [f"- Snapshot date(s): {', '.join(snap) or '(none)'}",
          f"- Permit rows: **{len(p):,}**"
          + (f" (from {raw_permit_rows:,} raw rows; the rest were exact duplicates once the "
             "personal columns were dropped)" if raw_permit_rows is not None else ""),
          f"- Distinct receipts: **{p['receipt'].nunique():,}**",
          f"- GWC final permits: **{len(tables['final_permits']):,}**", ""]

    lat, lon = p["latitude"], p["longitude"]
    has = lat.notna() & lon.notna()
    outside = has & ~(lat.between(*CO_LAT) & lon.between(*CO_LON))
    over = personal_info.over_precise_rows(p)
    lonely = personal_info.single_well_cells(p, id_column="receipt")
    cells = p[has].groupby([lat[has], lon[has]]).ngroups if has.any() else 0
    L += ["## Personal information (GOVERNANCE.md rule 3)", "",
          (f"- Coordinates rounded to {personal_info.PRECISION_DEG}°: rows with more "
           f"precision = **{len(over)}** (must be 0)"),
          f"- Rows with coordinates: {int(has.sum()):,} in {cells:,} cells of 0.01°",
          (f"- **Cells holding exactly one well: {lonely:,}** — the residual "
           "re-identification exposure a reviewer checks before a release"),
          f"- Coordinates outside Colorado's bounding box: {int(outside.sum()):,}", ""]

    if len(p):
        L += ["## Permits by division", "", _md_table(_counts(p["division"].astype("string"))), "",
              "## Current status (top 15)", "", _md_table(_counts(p["permitCurrentStatusDescr"])),
              "", "## Permit category", "", _md_table(_counts(p["permitCategoryDescr"])), ""]
        issued = pd.to_datetime(p["datePermitIssued"], errors="coerce").dt.year
        by_decade = (issued // 10 * 10).dropna().astype(int).astype(str) + "s"
        by_decade.name = "decade_issued"
        L += ["## Permits issued by decade", "",
              _md_table(_counts(by_decade, top=20).sort_values("decade_issued")), ""]
    dup = p.duplicated(["receipt", "locationType"], keep=False).sum() if len(p) else 0
    L += [(f"- Rows sharing a (receipt, locationType) after de-duplication: {int(dup):,} "
           "(the permit's other columns differ; kept as published)"), ""]
    if "actions" in tables:
        L += [actions_markdown(tables["actions"], p)]
    return "\n".join(L) + "\n"


def reconcile_actions(actions: pd.DataFrame, permits: pd.DataFrame) -> dict:
    """Does every action's ``receipt`` exist in the permit table (#140)? Returns the
    counts and up to 10 example receipts that don't."""
    known = set(permits["receipt"].astype(str))
    receipts = actions["receipt"].astype(str)
    missing = actions.loc[~receipts.isin(known)]
    return {"rows": len(actions), "receipts": int(receipts.nunique()),
            "missing_rows": len(missing), "missing_receipts": int(missing["receipt"].nunique()),
            "examples": sorted(missing["receipt"].astype(str).unique())[:10],
            "permits_without_action": int((~permits["receipt"].astype(str)
                                           .isin(set(receipts))).sum()) if len(actions) else None}


def actions_markdown(actions: pd.DataFrame, permits: pd.DataFrame) -> str:
    """The action-history section of the snapshot summary."""
    if actions.empty:
        return ("## Permit action history\n\n_Not fetched in this snapshot "
                "(`--sources` left out `dwr_permitaction`)._\n")
    r = reconcile_actions(actions, permits)
    by = pd.crosstab(actions["actionName"], "division " + actions["division"].astype("string"))
    by["total"] = by.sum(axis=1)
    by = by.sort_values("total", ascending=False).reset_index()
    by.columns = [str(c) for c in by.columns]
    years = pd.to_datetime(actions["actionDate"], errors="coerce").dt.year
    lines = ["## Permit action history", "",
             f"- Action rows: **{r['rows']:,}** on {r['receipts']:,} receipts; dates "
             f"{years.min():.0f}–{years.max():.0f}" if years.notna().any() else
             f"- Action rows: **{r['rows']:,}** on {r['receipts']:,} receipts",
             (f"- Actions whose `receipt` is not in `well-permits.csv`: **{r['missing_rows']:,}** "
              f"rows on {r['missing_receipts']:,} receipts"
              + (f" (e.g. {', '.join(r['examples'])})" if r["examples"] else "")),
             "", _md_table(by), ""]
    return "\n".join(lines) + "\n"


def write_report(text: str, name: str) -> Path:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    out = config.AUDIT / name
    out.write_text(text)
    return out
