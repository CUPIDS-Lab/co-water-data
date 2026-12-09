"""Audit: profile the retrieval, profile the processed data, reconcile vs. truth.

Three layers (Ehrlinger & Wöß): **profile** (describe what's there), **measure**
(metrics against the schema/dimensions), **monitor** (diff the reports over time).

- ``profile_raw``       — did the fetch return data? counts/shapes per source,
  straight off ``data/original/``. Catches an empty/failed retrieval *before*
  cleaning.
- ``audit_processed``   — full profile of the tidy CSV: rows per variable, null
  rates, distinct stations, date coverage, per-variable value ranges → Markdown.
- ``coverage_report``   — per-station period of record (different stations,
  different spans), the "full history per station" check.
- ``variables_report``  — the mechanical column profile (``docs/variables.csv``),
  the data dictionary's sanity check.
- ``network_summary``   — rows/stations per observing network (NOAA / CoCoRaHS /
  NRCS / CoAgMet / NCWCD), by joining ``stations.csv``. The climate analogue of the
  streamflow cross-source check: it surfaces the multi-network composition (and the
  NRCS/SNOTEL rows that overlap snowpack issue #11).
- ``reconcile``         — accuracy vs. a published figure (optional, non-blocking).
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd

from climate_stations import config

from co_pipeline_core import audit as _coreaudit


def _ts() -> str:
    return _dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def profile_raw(original_dir: Path | None = None) -> str:
    """Summarize what's on disk in ``data/original/`` -> Markdown (shared)."""
    return _coreaudit.profile_raw(original_dir or config.ORIGINAL, config.AUDIT)


def audit_processed(csv: Path | None = None) -> str:
    """Profile the tidy CSV → ``data/audit/summary-<ts>.md`` (returns the text)."""
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv, parse_dates=["datetime"])
    L = [f"# Processed audit — {_ts()}", "", f"Rows: **{len(df):,}**", ""]

    L += ["## Rows per variable", "",
          "| variable | unit | rows | stations | null values |", "|---|---|--:|--:|--:|"]
    for var, sub in df.groupby("variable"):
        unit = sub["unit"].dropna().iloc[0] if sub["unit"].notna().any() else "—"
        L.append(f"| {var} | {unit} | {len(sub):,} | {sub['site_id'].nunique()} "
                 f"| {sub['value'].isna().sum()} |")

    L += ["", "## Date coverage", "", "| earliest | latest |", "|---|---|"]
    L.append(f"| {df['datetime'].min():%Y-%m-%d} | {df['datetime'].max():%Y-%m-%d} |")

    L += ["", "## Value ranges per variable (sanity / outliers)", "",
          "| variable | unit | min | median | max |", "|---|---|--:|--:|--:|"]
    for var, sub in df.groupby("variable"):
        v = sub["value"].dropna()
        unit = sub["unit"].dropna().iloc[0] if sub["unit"].notna().any() else "—"
        if len(v):
            L.append(f"| {var} | {unit} | {v.min():,.2f} | {v.median():,.2f} | {v.max():,.2f} |")

    report = "\n".join(L) + "\n"
    out = config.AUDIT / f"summary-{_ts()}.md"
    out.write_text(report)
    return report


def coverage_report(csv: Path | None = None) -> pd.DataFrame:
    """Per-station period of record — makes 'different stations, different coverage'
    explicit. Each station is pulled for its *full* history (auto-clamped to its own
    record), so spans vary widely. Writes ``data/audit/coverage-<ts>.md``."""
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv)
    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    g = (df.groupby(["site_id", "site_name"], dropna=False)
           .agg(first=("datetime", "min"), last=("datetime", "max"),
                rows=("value", "size"), variables=("variable", "nunique")).reset_index())
    g["years"] = ((g["last"] - g["first"]).dt.days / 365.25).round(1)
    g = g.sort_values("first").reset_index(drop=True)

    def _d(x):  # NaT-safe date format
        return f"{x:%Y-%m-%d}" if pd.notna(x) else "—"

    span_lo, span_hi = g["first"].min(), g["last"].max()
    med = g["years"].median()
    L = [f"# Coverage per station — {_ts()}", "",
         f"{len(g)} stations · spanning {_d(span_lo)} → {_d(span_hi)} · "
         f"median record {med:.0f} yr" if pd.notna(med) else f"{len(g)} stations", "",
         "| station | first | last | years | vars | rows |", "|---|---|---|--:|--:|--:|"]
    for _, r in g.iterrows():
        L.append(f"| {r['site_name'] or r['site_id']} | {_d(r['first'])} | {_d(r['last'])} "
                 f"| {r['years']} | {int(r['variables'])} | {int(r['rows'])} |")
    out = config.AUDIT / f"coverage-{_ts()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n")
    return g


def variables_report(csv: Path | None = None) -> pd.DataFrame:
    """Auto-generated per-column profile → ``docs/variables.csv`` (dict sanity check)."""
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv)
    rows = []
    for col in df.columns:
        s = df[col]
        rows.append({"column": col, "dtype": str(s.dtype), "distinct": s.nunique(dropna=True),
                     "null_rate": round(s.isna().mean(), 4),
                     "sample": "; ".join(map(str, s.dropna().unique()[:5]))})
    out = pd.DataFrame(rows)
    (config.PROJECT_DIR / "docs").mkdir(exist_ok=True)
    out.to_csv(config.PROJECT_DIR / "docs" / "variables.csv", index=False)
    return out


def network_summary(csv: Path | None = None, stations_csv: Path | None = None) -> pd.DataFrame:
    """Rows/stations per observing network — the multi-network composition of the
    dataset. Joins the processed CSV to ``stations.csv`` on ``site_id`` to recover
    each station's ``network`` (``dataSource``). Flags the NRCS/SNOTEL stations whose
    ``swe_in`` overlaps snowpack issue #11. Writes ``data/audit/network-summary.json``."""
    csv = csv or config.CANONICAL_CSV
    stations_csv = stations_csv or config.STATIONS_CSV
    df = pd.read_csv(csv, dtype={"site_id": str})
    seed = pd.read_csv(stations_csv, dtype={"site_id": str})[["site_id", "network"]]
    merged = df.merge(seed, on="site_id", how="left")
    merged["network"] = merged["network"].fillna("(unknown)")
    out = []
    for net, sub in merged.groupby("network"):
        out.append({
            "network": net,
            "stations": int(sub["site_id"].nunique()),
            "rows": int(len(sub)),
            "variables": int(sub["variable"].nunique()),
            "has_swe": bool((sub["variable"] == "swe_in").any()),
        })
    res = pd.DataFrame(out, columns=["network", "stations", "rows", "variables", "has_swe"])
    res = res.sort_values("rows", ascending=False).reset_index(drop=True)
    (config.AUDIT / "network-summary.json").write_text(res.to_json(orient="records", indent=2))
    return res


def reconcile(expected_now: dict | None = None, csv: Path | None = None) -> pd.DataFrame:
    """Spot-check our latest value against a published figure (optional, non-blocking).

    ``expected_now`` maps ``(variable, site_id) -> value``, the most-recent daily
    value read off the agency's station page (CDSS / NOAA). Returns a frame with
    ``expected`` (yours), ``got`` (our latest value for that station+variable, or
    null if absent), and ``match`` — True when ``|got - expected|`` is within
    ``max(0.1, 0.05 * |expected|)``. A False is a discrepancy to investigate before
    publishing."""
    expected_now = expected_now or {}
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv, parse_dates=["datetime"], dtype={"site_id": str})
    out = []
    latest = df.sort_values("datetime").groupby(["variable", "site_id"]).tail(1)
    for (variable, sid), exp in expected_now.items():
        got = latest[(latest["variable"] == variable) & (latest["site_id"] == str(sid))]["value"]
        got_v = float(got.iloc[0]) if len(got) and pd.notna(got.iloc[0]) else None
        out.append({"variable": variable, "site_id": str(sid), "expected": exp, "got": got_v,
                    "match": got_v is not None and abs(got_v - exp) <= max(0.1, 0.05 * abs(exp))})
    res = pd.DataFrame(out, columns=["variable", "site_id", "expected", "got", "match"])
    (config.AUDIT / "reconcile.json").write_text(res.to_json(orient="records", indent=2))
    return res


# ── GHCN-Daily cross-check (issue #81) ────────────────────────────────────────
GHCN_TOL = {"temp_max_f": 0.5, "temp_min_f": 0.5}   # degF: allow unit-conversion rounding
GHCN_TOL_DEFAULT = 0.005                             # in: same report to the hundredth
GHCN_RESULT_COLUMNS = ["site_id", "network", "ghcn_id", "variable", "shared_days",
                       "agree_rate", "agree_rate_cdss_minus_1d", "flag_rows",
                       "flag_agree_rate", "first", "last"]


def reconcile_ghcn(ghcn: pd.DataFrame, csv: Path | None = None,
                   stations_csv: Path | None = None, write: bool = True) -> pd.DataFrame:
    """Day-by-day agreement of CDSS series with the same station's GHCN-Daily series.

    ``ghcn`` is ``ghcn.parse`` output (any number of stations). For each
    ``(site_id, variable)`` reports the shared days, the share of them whose values
    agree within ``GHCN_TOL`` (0.005 in; 0.5 degF), the same share after shifting
    CDSS back one day (``agree_rate_cdss_minus_1d``: a one-day offset in the CDSS
    copy shows up as a low ``agree_rate`` and a high shifted rate), and, over days
    where GHCN-Daily has flags, the share where CDSS carries the same position-
    tagged flags. A fidelity check against the upstream archive, not an independent
    measurement. Writes ``data/audit/reconcile-ghcn.json``."""
    csv = csv or config.CANONICAL_CSV
    stations_csv = stations_csv or config.STATIONS_CSV
    from climate_stations import ghcn as _ghcn  # local import: keep audit import-light

    df = pd.read_csv(csv, dtype={"site_id": str, "qa_flag": str})
    df["datetime"] = pd.to_datetime(df["datetime"]).dt.strftime("%Y-%m-%d")
    seed = pd.read_csv(stations_csv, dtype=str)[["site_id", "network", "site_id_network"]]
    g = ghcn.copy()
    g["site_id"] = g["site_id"].astype(str)
    g["datetime"] = pd.to_datetime(g["datetime"]).dt.strftime("%Y-%m-%d")

    out = []
    for (site, var), gg in g.groupby(["site_id", "variable"]):
        cd = df[(df["site_id"] == site) & (df["variable"] == var)].dropna(subset=["value"])
        if cd.empty:
            continue
        tol = GHCN_TOL.get(var, GHCN_TOL_DEFAULT)
        m = cd.merge(gg, on="datetime", how="inner")
        shifted = cd.assign(datetime=(pd.to_datetime(cd["datetime"]) - pd.Timedelta(days=1))
                            .dt.strftime("%Y-%m-%d")).merge(gg, on="datetime", how="inner")
        if m.empty:
            continue
        agree = ((m["value"] - m["ghcn_value"]).abs() <= tol)
        agree_s = ((shifted["value"] - shifted["ghcn_value"]).abs() <= tol) if len(shifted) else None
        flagged = m[m["ghcn_flag"].notna()]
        st = seed[seed["site_id"] == site]
        net = st["network"].iloc[0] if len(st) else None
        out.append({
            "site_id": site, "network": net,
            "ghcn_id": _ghcn.ghcn_id(net, st["site_id_network"].iloc[0]) if len(st) else None,
            "variable": var, "shared_days": len(m),
            "agree_rate": round(float(agree.mean()), 4),
            "agree_rate_cdss_minus_1d": round(float(agree_s.mean()), 4) if agree_s is not None else None,
            "flag_rows": len(flagged),
            "flag_agree_rate": round(float((flagged["qa_flag"].fillna("") == flagged["ghcn_flag"]).mean()), 4)
            if len(flagged) else None,
            "first": m["datetime"].min(), "last": m["datetime"].max(),
        })
    res = pd.DataFrame(out, columns=GHCN_RESULT_COLUMNS)
    if write:
        config.AUDIT.mkdir(parents=True, exist_ok=True)
        (config.AUDIT / "reconcile-ghcn.json").write_text(res.to_json(orient="records", indent=2))
    return res
