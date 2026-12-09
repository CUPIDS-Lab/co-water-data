"""Audit: profile the retrieval and the three processed tables.

- ``profile_raw``     — did the fetch return data? (shared, ``co_pipeline_core``)
- ``audit_processed`` — rows per table and division, units, date coverage, the
  admin-number recomputation check, the net-amount ↔ transaction join, and the
  personal-information check → ``data/audit/summary-<ts>.md``.

The core's ``audit_processed`` profiles a long time series, which this is not, so
the processed audit is domain code here.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import personal_info

from water_rights import codes, config, priority, privacy

CO_LAT, CO_LON = (36.9, 41.1), (-109.1, -102.0)   # Colorado bounding box, padded


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw(original_dir: Path | None = None) -> str:
    """Summarize what's on disk in ``data/original/`` → Markdown (shared)."""
    return _coreaudit.profile_raw(original_dir or config.ORIGINAL, config.AUDIT)


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"wdid": str, "associated_wdid": str, "plan_wdid": str, "plan_type": str,
                                    "gnis_id": str, "priority_number": str})


def admin_check(df: pd.DataFrame) -> tuple[int, int]:
    """(rows checked, rows whose DWR admin number equals the recomputation)."""
    sub = df[df["appropriation_date"].notna() & df["admin_number"].notna()]
    if sub.empty:
        return 0, 0
    chk = priority.check(sub)
    return len(chk), int(chk["admin_number_matches"].sum())


def audit_processed() -> str:
    net, tx, st = (_read(config.NET_AMOUNTS_CSV), _read(config.TRANSACTIONS_CSV),
                   _read(config.STRUCTURES_CSV))
    L = [f"# Water-rights processed audit — {_ts()}", ""]
    vint = sorted(set(net.get("vintage", pd.Series(dtype=str)).dropna())
                  | set(tx.get("vintage", pd.Series(dtype=str)).dropna()))
    L += [f"Snapshot(s): {', '.join(vint) or '—'}", "",
          "| table | rows | distinct WDIDs |", "|---|--:|--:|",
          f"| net-amounts | {len(net):,} | {net['wdid'].nunique():,} |",
          f"| transactions | {len(tx):,} | {tx['wdid'].nunique():,} |",
          f"| structures | {len(st):,} | {st['wdid'].nunique():,} |", ""]

    L += ["## Net amounts per division × unit", "",
          "| division | unit | rights | net absolute | net conditional |", "|---|---|--:|--:|--:|"]
    for (div, unit), sub in net.groupby(["division", "unit"], dropna=False):
        L.append(f"| {div} | {unit} | {len(sub):,} | {sub['net_absolute'].sum():,.2f} "
                 f"| {sub['net_conditional'].sum():,.2f} |")
    neg = int(((net[["net_absolute", "net_conditional"]] < 0).any(axis=1)).sum()) if len(net) else 0
    L += ["", (f"Rows with a negative net amount: **{neg}** · rows with no unit: "
               f"**{int(net['unit'].isna().sum())}**"), ""]

    L += ["## Date coverage (appropriation date)", "", "| table | earliest | latest |",
          "|---|---|---|"]
    for name, df in (("net-amounts", net), ("transactions", tx)):
        d = df["appropriation_date"].dropna()
        L.append(f"| {name} | {d.min() if len(d) else '—'} | {d.max() if len(d) else '—'} |")

    L += ["", "## Admin-number recomputation", "",
          ("DWR's `adminNumber` vs. the documented formula (`water_rights.priority`). "
           "Mismatches are expected for exchanges, nontributary groundwater and some wells, "
           "which DWR tabulates by other rules."), "",
          "| table | checked | matches | share |", "|---|--:|--:|--:|"]
    for name, df in (("net-amounts", net), ("transactions", tx)):
        n, m = admin_check(df)
        L.append(f"| {name} | {n:,} | {m:,} | {(m / n if n else 0):.1%} |")

    key = ["wdid", "admin_number", "order_number"]
    if len(net) and len(tx):
        nk = set(map(tuple, net[key].astype(str).values))
        tk = set(map(tuple, tx[key].astype(str).values))
        L += ["", "## Net amounts ↔ transactions", "",
              f"- Net-amount priorities with ≥1 transaction: **{len(nk & tk):,} / {len(nk):,}**",
              (f"- Transaction priorities with no net-amount row (e.g. fully abandoned): "
               f"**{len(tk - nk):,}**")]

    L += ["", "## Code legends (#143)", ""]
    if len(tx):
        unknown = codes.unknown_codes(tx["adjudication_type"])
        plans = codes.load(codes.PLAN_TYPES_CSV)
        new_plans = sorted(set(tx["plan_type"].dropna().astype(str)) - set(plans["code"]))
        decoded = set(plans.loc[plans["status"] == "decoded", "code"])
        counts = tx["plan_type"].dropna().astype(str).value_counts()
        L += [(f"- `adjudication_type` codes not in DWR's legend "
               f"(`data/lookups/adjudication-types.csv`): **{len(unknown)}**"
               + (f" ({', '.join(f'`{k}` x{v:,}' for k, v in unknown.items())})" if unknown else "")),
              ("- `plan_type` decoded (HydroBase `aug_role` legend): "
               + (", ".join(f"`{k}` x{v:,}" for k, v in counts.items() if k in decoded) or "none")),
              ("- `plan_type` undecoded (no published meaning; `plan_type_decoded` is null): "
               + (", ".join(f"`{k}` x{v:,}" for k, v in counts.items() if k not in decoded)
                  or "none")),
              (f"- `plan_type` codes not yet listed in `data/lookups/plan-types.csv`: "
               f"**{len(new_plans)}**" + (f" ({', '.join(new_plans)})" if new_plans else ""))]

    red = st["privacy_redacted"].astype(str).str.lower() == "true"
    single_cells = personal_info.single_well_cells(st[red], id_column="wdid")
    leaked = int((red & st["structure_name"].notna()).sum())
    off = int((st["latitude"].notna() & ~st["latitude"].between(*CO_LAT)).sum()
              + (st["longitude"].notna() & ~st["longitude"].between(*CO_LON)).sum())
    L += ["", "## Personal information (#93)", "",
          (f"- Well structures: name dropped, coordinates generalized to 0.01°: "
           f"**{int(red.sum()):,} / {len(st):,}**"),
          f"- Redacted structures still carrying a name: **{leaked}** (must be 0)",
          (f"- 0.01° cells holding exactly one well (residual-risk check, GOVERNANCE rule 3): "
           f"**{single_cells}**"),
          f"- Coordinates outside Colorado's bounding box: **{off}**", ""]
    L += ["## Structure types", "", "| type | structures | name published |", "|---|--:|---|"]
    for t, sub in st.groupby("structure_type", dropna=False):
        L.append(f"| {t} | {len(sub):,} | {'yes' if privacy.name_is_public(t) else 'no (well)'} |")

    errs = config.AUDIT / "fetch_errors.json"
    n_err = len(json.loads(errs.read_text())) if errs.exists() else 0
    L += ["", f"Fetch errors this run: **{n_err}** (`data/audit/fetch_errors.json`)"]

    report = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(report)
    return report
