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
- ``reconcile``        — accuracy check: our storage on dated anchor days against
  values published outside the API we pull from
  (``data/lookups/reconcile_anchors.csv``; see ``docs/survey-notes.md``).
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


ANCHORS_CSV = "reconcile_anchors.csv"
RECONCILE_JSON = "reconcile.json"
RECONCILE_COLUMNS = ["source", "reservoir_id", "date", "expected_af", "got_af", "got_date",
                     "diff_pct", "match", "reference_url"]


def _tolerance(expected: float) -> float:
    """1 % of the reference value, or 1 acre-foot for tiny reservoirs."""
    return max(1.0, 0.01 * abs(expected))


def load_anchors(sources: list[str] | None = None) -> pd.DataFrame:
    """The committed reconciliation anchors (``data/lookups/reconcile_anchors.csv``,
    built by ``scripts/build_reconcile_anchors.py``): one storage value per
    reservoir and date, read from a reference outside the API we pull from."""
    a = pd.read_csv(config.LOOKUPS / ANCHORS_CSV, dtype={"reservoir_id": str})
    return a[a["source"].isin(sources)] if sources else a


def reconcile(expected_totals: dict | None = None, csv: Path | None = None, *,
              anchors: pd.DataFrame | None = None,
              sources: list[str] | None = None) -> pd.DataFrame:
    """Compare our ``storage_af`` with independently published values (#38).

    **Dated anchors (default).** For each row of ``anchors`` (default: the
    committed ``reconcile_anchors.csv``, limited to ``sources``), take our value for
    that reservoir **on that date**. ``match`` is True when ``|got - expected|`` is
    within ``max(1, 1 %)``. A missing value (reservoir or date absent) is a
    mismatch. Writes ``data/audit/reconcile.json``. Because the anchors are dated,
    the result does not drift as storage changes: a mismatch means our extraction
    changed (units, ids, day alignment, a dropped reservoir) or the source revised
    a past value.

    **Ad hoc spot-check.** ``expected_totals`` maps ``(source, reservoir_id) ->
    storage_af`` read off an agency page now; each is compared with our *latest*
    value. Writes ``data/audit/reconcile-adhoc.json`` so it never overwrites the
    anchored result.
    """
    csv = csv or config.CANONICAL_CSV
    df = pd.read_csv(csv, usecols=["source", "reservoir_id", "datetime", "variable", "value"],
                     dtype={"reservoir_id": str}, parse_dates=["datetime"])
    stor = df[(df["variable"] == "storage_af") & df["value"].notna()]
    out = []
    if expected_totals is not None:
        latest = stor.sort_values("datetime").groupby(["source", "reservoir_id"]).tail(1)
        for (src, rid), exp in expected_totals.items():
            hit = latest[(latest["source"] == src) & (latest["reservoir_id"] == rid)]
            out.append((src, rid, None, exp, hit))
        name = "reconcile-adhoc.json"
    else:
        anchors = load_anchors(sources) if anchors is None else anchors
        for a in anchors.itertuples(index=False):
            hit = stor[(stor["source"] == a.source) & (stor["reservoir_id"] == a.reservoir_id)
                       & (stor["datetime"] == pd.Timestamp(a.date))]
            out.append((a.source, a.reservoir_id, a.date, float(a.expected_af), hit,
                        a.reference_url))
        name = RECONCILE_JSON
    rows = []
    for src, rid, date, exp, hit, *ref in out:
        got = float(hit["value"].iloc[0]) if len(hit) else None
        rows.append({"source": src, "reservoir_id": rid, "date": date, "expected_af": exp,
                     "got_af": got,
                     "got_date": f"{hit['datetime'].iloc[0]:%Y-%m-%d}" if len(hit) else None,
                     "diff_pct": round(100 * (got - exp) / exp, 3) + 0.0 if got is not None and exp else None,
                     "match": got is not None and abs(got - exp) <= _tolerance(exp),
                     "reference_url": ref[0] if ref else None})
    res = pd.DataFrame(rows, columns=RECONCILE_COLUMNS)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    records = res.astype(object).where(res.notna(), None).to_dict(orient="records")
    (config.AUDIT / name).write_text(json.dumps(records, indent=2) + "\n")
    return res


# ── coverage gate (#41) ──────────────────────────────────────────────────────
EXPECT_RECENT_DAYS = 365

# Stations the gate expects to be empty (#201): still in the seed and still
# fetched, but their absence from the CSV does not fail a run. Every run lists
# them in ``coverage_gaps.json`` (``known_empty``) and flags any that starts
# returning values (``known_empty_with_data``) so it can be taken off this list.
# Add a station only on a maintainer decision, with the reason and the date.
KNOWN_EMPTY: dict[tuple[str, str], dict] = {
    ("dwr_cdss", "4103652A"): {
        "reservoir_name": "GARNET MESA RESERVOIR",
        "reason": ("CDSS returns only null STORAGE values and no ELEV series (404); "
                   "the telemetry station reports but has never published a value."),
        "since": "2026-12-09",
        "decision": "https://github.com/CUPIDS-Lab/co-water-data/issues/201",
    },
}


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
    means every expected reservoir has at least one non-null value, except the
    stations in :data:`KNOWN_EMPTY` (#201). Those are never in ``missing``: each
    run lists every one under ``known_empty`` (with ``has_data`` and, when empty,
    the reason this run found), and any that now has values under
    ``known_empty_with_data`` — a signal to take it off the list.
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
    known_empty = []
    for key, info in KNOWN_EMPTY.items():
        if sources and key[0] not in sources:
            continue
        known_empty.append({"source": key[0], "reservoir_id": key[1], **info,
                            "has_data": key in present})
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
        if key in KNOWN_EMPTY:
            k = next(k for k in known_empty if (k["source"], k["reservoir_id"]) == key)
            k.update(found=reason, found_detail=detail)
            continue
        missing.append({"source": row.source, "reservoir_id": row.reservoir_id,
                        "reservoir_name": row.reservoir_name, "reason": reason,
                        "detail": detail})
    by_reason: dict[str, int] = {}
    for m in missing:
        by_reason[m["reason"]] = by_reason.get(m["reason"], 0) + 1
    n_known = sum("found" in k for k in known_empty)
    out = {"expected": len(expected),
           "present": len(expected) - len(missing) - n_known,
           "missing_by_reason": by_reason, "missing": missing,
           "known_empty": known_empty,
           "known_empty_with_data": [k for k in known_empty if k["has_data"]]}
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "coverage_gaps.json").write_text(json.dumps(out, indent=2))
    return out


def coverage_markdown(gaps: dict) -> str:
    """The coverage gate as a Markdown section for ``summary-latest.md``: missing
    reservoirs, every known-empty station, and a warning for any known-empty
    station that now has values."""
    L = ["", "## Coverage gate", "",
         (f"{gaps['present']} of {gaps['expected']} expected reservoirs present; "
          f"{len(gaps['missing'])} missing.")]
    if gaps["missing"]:
        L += ["", "| source | reservoir | reason | detail |", "|---|---|---|---|"]
        L += [f"| {m['source']} | {m['reservoir_id']} {m['reservoir_name']} | {m['reason']} "
              f"| {m['detail']} |" for m in gaps["missing"]]
    if gaps.get("known_empty_with_data"):
        L += ["", "**⚠ A known-empty station now has values — take it off "
              "`audit.KNOWN_EMPTY` (#201):** "
              + ", ".join(f"`{k['reservoir_id']}` ({k['reservoir_name']})"
                          for k in gaps["known_empty_with_data"])]
    if gaps.get("known_empty"):
        L += ["", "Known-empty stations (expected to have no values; not counted as missing):",
              "", "| source | reservoir | since | this run | reason |", "|---|---|---|---|---|"]
        L += [f"| {k['source']} | {k['reservoir_id']} {k['reservoir_name']} | {k['since']} | "
              f"{'**has data**' if k['has_data'] else k.get('found', 'not expected')} | "
              f"{k['reason']} |" for k in gaps["known_empty"]]
    return "\n".join(L) + "\n"
