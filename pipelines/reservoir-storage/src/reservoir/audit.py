"""Audit: profile the retrieval, profile the processed data, reconcile vs. truth.

Three layers (Ehrlinger & Wöß): **profile** (describe what's there), **measure**
(metrics against the schema/dimensions), **monitor** (diff the reports over time).

- ``profile_raw``      — for nb-02: did the fetch return data? counts/shapes per
  source, straight off ``data/original/``. Catches an empty/failed retrieval
  *before* cleaning.
- ``audit_processed``  — full profile of the tidy CSV: rows per source, null
  rates, distinct values, date coverage, per-variable value ranges → Markdown.
- ``variables_report`` — the mechanical column profile (``docs/variables.csv``),
  the data dictionary's sanity check.
- ``reconcile``        — accuracy check against each source's own published
  top-line (e.g. current reservoir storage shown on the agency page). Scaffolded;
  fill the expected totals as they are confirmed (see ``docs/survey-notes.md``).
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd

from reservoir import config

from co_pipeline_core import audit as _coreaudit


def _ts() -> str:
    return _dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def profile_raw(original_dir: Path | None = None) -> str:
    """Summarize what's on disk in ``data/original/`` -> Markdown (shared)."""
    return _coreaudit.profile_raw(original_dir or config.ORIGINAL, config.AUDIT)


def audit_processed(csv: Path | None = None) -> str:
    """Profile the tidy CSV -> ``data/audit/summary-<ts>.md`` (shared)."""
    return _coreaudit.audit_processed(csv or config.CANONICAL_CSV, config.AUDIT, id_col="reservoir_id", entity="reservoirs")


def coverage_report(csv: Path | None = None) -> pd.DataFrame:
    """Per-reservoir period of record — makes 'different sites, different coverage'
    explicit. Each site is pulled for its *full* history (auto-clamped to its own
    record), so spans vary widely. Writes ``data/audit/coverage-<ts>.md``."""
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv)
    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    g = (df.groupby(["source", "reservoir_id", "reservoir_name"], dropna=False)
           .agg(first=("datetime", "min"), last=("datetime", "max"),
                rows=("value", "size")).reset_index())
    g["years"] = ((g["last"] - g["first"]).dt.days / 365.25).round(1)
    g = g.sort_values("first").reset_index(drop=True)

    def _d(x):  # NaT-safe date format
        return f"{x:%Y-%m-%d}" if pd.notna(x) else "—"

    span_lo, span_hi = g["first"].min(), g["last"].max()
    med = g["years"].median()
    L = [f"# Coverage per reservoir — {_ts()}", "",
         f"{len(g)} reservoirs · spanning {_d(span_lo)} → {_d(span_hi)} · "
         f"median record {med:.0f} yr" if pd.notna(med) else f"{len(g)} reservoirs", "",
         "| source | reservoir | first | last | years | rows |", "|---|---|---|---|--:|--:|"]
    for _, r in g.iterrows():
        L.append(f"| {r['source']} | {r['reservoir_name'] or r['reservoir_id']} | "
                 f"{_d(r['first'])} | {_d(r['last'])} | {r['years']} | {int(r['rows'])} |")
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


def reconcile(expected_totals: dict | None = None, csv: Path | None = None) -> pd.DataFrame:
    """Spot-check our latest storage value against the agency's own published figure.

    ``expected_totals`` maps ``(source, reservoir_id) -> storage_af``, where the value
    is the current storage (acre-feet) read off the agency's current-conditions page
    (DWR: dwr.colorado.gov station search; RISE: data.usbr.gov/rise). Returns a frame
    with ``expected_af`` (yours), ``got_af`` (our latest ``storage_af`` for that
    reservoir, or null if absent), and ``match`` — True when ``|got - expected|`` is
    within ``max(1, 0.01 * expected)`` (1%, or 1 AF for tiny reservoirs). A False is a
    discrepancy to investigate before publishing (units / wrong id / stale / not
    fetched). Optional and non-blocking; see ``docs/survey-notes.md`` (Reconciliation).
    """
    expected_totals = expected_totals or {}
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv, parse_dates=["datetime"])
    out = []
    latest = (df[df["variable"] == "storage_af"]
              .sort_values("datetime").groupby(["source", "reservoir_id"]).tail(1))
    for (src, rid), exp in expected_totals.items():
        got = latest[(latest["source"] == src) & (latest["reservoir_id"] == rid)]["value"]
        got_v = float(got.iloc[0]) if len(got) else None
        out.append({"source": src, "reservoir_id": rid, "expected_af": exp,
                    "got_af": got_v,
                    "match": got_v is not None and abs(got_v - exp) <= max(1.0, 0.01 * exp)})
    res = pd.DataFrame(out, columns=["source", "reservoir_id", "expected_af", "got_af", "match"])
    (config.AUDIT / "reconcile.json").write_text(res.to_json(orient="records", indent=2))
    return res


# ── coverage gate (#41) ──────────────────────────────────────────────────────
EXPECT_RECENT_DAYS = 365


def expected_reservoirs(sources: list[str] | None = None) -> pd.DataFrame:
    """The seed reservoirs that should have data. RISE: every row with a storage
    item id. DWR: every station whose seed period of record (``end_date``) ends
    within :data:`EXPECT_RECENT_DAYS` of the newest ``end_date`` in the seed, i.e.
    the station was reporting when the seed was built."""
    seed = pd.read_csv(config.LOOKUPS / "reservoirs.csv", dtype=str)
    if sources:
        seed = seed[seed["source"].isin(sources)]
    rise = seed[(seed["source"] == "reclamation_rise")
                & seed["rise_item_ids"].fillna("").str.contains('"storage_af": [0-9]')]
    dwr = seed[seed["source"] == "dwr_cdss"].copy()
    end = pd.to_datetime(dwr["end_date"], errors="coerce")
    dwr = dwr[end >= end.max() - pd.Timedelta(days=EXPECT_RECENT_DAYS)]
    return pd.concat([rise, dwr])[["source", "reservoir_id", "reservoir_name"]]


def _read_json(path: Path) -> list:
    return json.loads(path.read_text()) if path.exists() else []


def coverage_gaps(sources: list[str] | None = None, csv: Path | None = None) -> dict:
    """Which expected reservoirs are missing from the CSV, and why.

    Each missing reservoir gets one reason, from its artifacts' fate in this run:
    ``fetch_error`` (a request failed: HTTP 403 throttle, 5xx, timeout — a silent
    drop), ``parse_error``, ``screened`` (every value failed ``reservoir.screen``),
    ``no_data`` (every request answered 404 "zero records",
    or only null values came back — real no-data), or ``not_fetched``. Writes
    ``data/audit/coverage_gaps.json`` and returns the same dict; ``missing`` empty
    means every expected reservoir has at least one non-null value.
    """
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv, usecols=["source", "reservoir_id", "value"], dtype={"reservoir_id": str})
    present = set(map(tuple, df.dropna(subset=["value"])[["source", "reservoir_id"]]
                      .drop_duplicates().to_numpy()))
    errors = _read_json(config.AUDIT / "fetch_errors.json")
    nodata = _read_json(config.AUDIT / "fetch_nodata.json")
    parse_errs = _read_json(config.AUDIT / "extraction_errors.json")
    err_files = {(e["source"], e.get("file")): e["error"] for e in errors}
    nodata_files = {(e["source"], e.get("file")) for e in nodata}
    parse_files = {(e["source"], Path(e["artifact"]).name) for e in parse_errs}
    screened_csv = config.AUDIT / "screened_out.csv"
    screened = (set(map(tuple, pd.read_csv(screened_csv, usecols=["source", "reservoir_id"],
                                           dtype=str).drop_duplicates().to_numpy()))
                if screened_csv.exists() else set())

    arts: dict[tuple, list] = {}
    for slug, src in config.get_sources().items():
        if sources and slug not in sources:
            continue
        for art in src.discover():
            arts.setdefault((slug, art.metadata.get("reservoir_id")), []).append(art)

    expected = expected_reservoirs(sources)
    missing = []
    for row in expected.itertuples(index=False):
        key = (row.source, row.reservoir_id)
        if key in present:
            continue
        files = [(row.source, a.local_path.name) for a in arts.get(key, [])]
        failed = [err_files[f] for f in files if f in err_files]
        if failed:
            reason, detail = "fetch_error", failed[0]
        elif any(f in parse_files for f in files):
            reason, detail = "parse_error", "see extraction_errors.json"
        elif key in screened:
            reason, detail = "screened", "every value failed the plausibility screen"
        elif files and all(f in nodata_files or a.local_path.exists()
                           for f, a in zip(files, arts[key])):
            reason, detail = "no_data", "404 zero records or only null values"
        else:
            reason, detail = "not_fetched", "no raw file and no fetch record"
        missing.append({"source": row.source, "reservoir_id": row.reservoir_id,
                        "reservoir_name": row.reservoir_name, "reason": reason,
                        "detail": detail})
    by_reason: dict[str, int] = {}
    for m in missing:
        by_reason[m["reason"]] = by_reason.get(m["reason"], 0) + 1
    out = {"expected": len(expected),
           "present": len(expected) - len(missing),
           "missing_by_reason": by_reason, "missing": missing}
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "coverage_gaps.json").write_text(json.dumps(out, indent=2))
    return out
