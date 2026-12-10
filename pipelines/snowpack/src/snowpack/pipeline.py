"""Headless pipeline entrypoint — ``python -m snowpack.pipeline``.

Runs the four stages the notebook orchestrates (retrieve → audit → cleanup →
publish) without Jupyter, so CI can refresh the dataset on a schedule. This is a
thin CLI over ``fetch`` / ``audit`` / ``clean`` — **no new data logic**; the
notebook stays the human-facing narrative, this is its automatable twin.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live) | offline 1-station demo seed (``--mode demo``)
2. audit-raw  ``audit.profile_raw``     — did the fetch return data?
3. clean      ``clean.run(fail_on_empty=…)`` → tidy CSV + provenance, and the
              snow-course survey-date audit ``data/audit/survey_date_repairs.csv``
              (#222, counted in ``summary-latest.md``). The
              composite-key de-dup inside ``clean.run`` *is* the append: a full
              rebuild yields a superset of last month plus new rows, and self-heals
              upstream revisions/backfills a pure append would miss.
4. audit      ``audit.audit_processed`` + ``coverage_report`` + ``variables_report``
              + ``basin_percent_normal`` (the signature snowpack product; on a
              live run ``medians.fetch`` first gets NRCS's published medians in
              one AWDB request, issue #223) +
              ``reconcile_cross_source`` (SNOTEL↔snow-course co-location);
              ``reconcile_basin_pct_normal`` is the optional accuracy gate vs. the
              NRCS basin report. On a full live run, ``snapshots.write_snapshot``
              then freezes the basin and station % of normal into a dated,
              append-only pair under ``data/processed/snapshots/`` (issue #78).
5. publish    finalize the local deliverable + a stable-named ``summary-latest.md``.

Exit codes
----------
0 ok · 1 clean produced zero rows (layout/endpoint regression) · 2 reconcile
mismatch · 3 retrieval produced no raw files (empty/failed live pull) · 4 partial:
a live run finished but some stations failed to fetch after retries (#232). The
outputs are written, the stations are listed in ``summary-latest.md``, and the
monthly refresh fails visibly instead of depositing a short draft. A re-run with
``--no-fresh`` fetches only the missing stations.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

import pandas as pd

from snowpack import audit, clean, config, fetch, medians, snapshots, survey_dates

# Exit codes (documented above; the workflow keys its failure handling off these).
EX_OK, EX_EMPTY, EX_RECONCILE, EX_NO_RAW, EX_PARTIAL = 0, 1, 2, 3, 4

DEMO_SITE = "680:CO:SNTL"  # Park Cone SNOTEL — the demo station (must exist in sites.csv)
# Last day of the SNOTEL fixture: the demo's as-of date. The median fixture is the
# real AWDB median response for the 7 days up to it.
DEMO_AS_OF = "2020-02-04"


def _seed_demo() -> None:
    """Offline smoke path: seed one SNOTEL fixture so ``clean`` has something to do
    (mirrors the notebook's demo cell). No network — lets CI exercise the whole
    retrieve→publish flow on every PR without hitting the live API."""
    registry = config.get_sources()
    fx = config.PROJECT_DIR / "tests" / "fixtures" / "nrcs_snotel_sample.json"
    art = next(a for a in registry["nrcs_snotel"].discover(sites={DEMO_SITE}))
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(fx, art.local_path)
    med = medians.raw_path(DEMO_AS_OF)              # fixture-backed NRCS medians
    med.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(config.PROJECT_DIR / "tests" / "fixtures" / "nrcs_median_sample.json", med)


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*.json") if p.name != "manifest.json"]


def _clear_original() -> None:
    """Empty ``data/original/`` for a fresh run, but keep tracked placeholders
    (``.gitkeep``) so a fresh run does not show up as a deletion in git."""
    for child in config.ORIGINAL.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def retrieve(*, mode: str, fresh: bool, sources: list[str] | None,
             sites: set[str] | None) -> int:
    """Stage 1. ``fresh`` clears ``data/original/`` first (full rebuild) so the
    CSV reflects exactly this run. Returns the raw-file count afterwards."""
    if fresh and config.ORIGINAL.exists():
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        fetch.fetch_all(sources=sources, sites=sites)
    else:
        _seed_demo()
    return len(_raw_files())


def publish(summary: str) -> Path:
    """Stage 5 (local). Finalize a stable-named summary the CI surfaces in the run
    and uploads as an artifact. External publication to **Dataverse** is wired in
    the workflow, not here (see ``.github/workflows`` and ``dataverse/``)."""
    out = config.AUDIT / "summary-latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(summary)
    return out


def snapshot(*, run_id: str, log=print) -> list:
    """Write today's dated, append-only basin % of normal snapshot (issue #78). An
    existing snapshot for today is left untouched: the first full run of a day is the
    record for that day. Without NRCS medians (#223) no snapshot is written."""
    try:
        paths = snapshots.write_snapshot(run_id=run_id)
    except snapshots.SnapshotExistsError as err:
        log(f"      snapshot: skipped — {err}")
        return []
    except medians.MediansUnavailable as err:
        log(f"✗ snapshot: skipped — {err}")
        return []
    if paths:
        log(f"      snapshot: wrote {', '.join(p.name for p in paths)} (run_id={run_id})")
    else:
        log("      snapshot: skipped — no SNOTEL SWE in the processed data")
    return paths


def station_fetch_errors() -> list[dict]:
    """The station fetches that still failed after retries in the last live
    retrieval (``data/audit/fetch_errors.json``; the median request's own error,
    #223, is not a station and is left out)."""
    path = config.AUDIT / "fetch_errors.json"
    if not path.exists():
        return []
    return [e for e in json.loads(path.read_text()) if e.get("source") != medians.SOURCE]


def missing_stations_markdown(errors: list[dict]) -> str:
    """The summary section listing stations a live run could not fetch (#232)."""
    lines = ["", "", "## Stations not fetched", "",
             f"{len(errors)} station(s) failed after retries, so this run is **partial** "
             "(exit 4). Re-run with `--no-fresh` to fetch only these.", "",
             "| source | station | name | error |", "|---|---|---|---|"]
    for e in errors:
        err = str(e.get("error", "")).replace("|", "/")[:120]
        lines.append(f"| {e.get('source', '')} | {e.get('site_id') or e.get('url', '')} "
                     f"| {e.get('site_name') or ''} | {err} |")
    return "\n".join(lines) + "\n"


def _log_fetch_error(url: str, err: Exception) -> None:
    """Append a failed median fetch to ``data/audit/fetch_errors.json``."""
    path = config.AUDIT / "fetch_errors.json"
    errors = json.loads(path.read_text()) if path.exists() else []
    errors.append({"source": medians.SOURCE, "url": url,
                   "error": f"{type(err).__name__}: {err}",
                   "at": _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(errors, indent=2))


def fetch_medians(data: pd.DataFrame, *, log=print) -> None:
    """Live runs: fetch NRCS's published medians for every SNOTEL station in
    ``data`` in ONE AWDB request, for the 7 days up to the latest SNOTEL SWE date
    (the as-of date basin % of normal uses). A failure is logged, not fatal: basin
    % of normal and the snapshot are then skipped."""
    sw = data[(data["source"] == "nrcs_snotel") & (data["variable"] == "swe_in")]
    if sw.empty:
        return
    target = pd.to_datetime(sw["datetime"]).max().normalize()
    triplets = sorted(sw["site_id"].dropna().unique())
    try:
        path = medians.fetch(target, triplets)
    except Exception as err:  # noqa: BLE001 — durable, not fatal
        _log_fetch_error(medians.artifact(target, triplets).url, err)
        log(f"✗ NRCS medians: fetch failed ({type(err).__name__}: {err}); "
            "basin % of normal and the snapshot will be skipped")
        return
    n = medians.parse(path)["site_id"].nunique() if path else 0
    log(f"      NRCS medians: 1 request, {len(triplets)} stations, as of {target:%Y-%m-%d} "
        f"→ {n} with a median")


def run(*, mode: str = "live", fresh: bool = True, sources: list[str] | None = None,
        sites: set[str] | None = None, fail_on_empty: bool = True,
        reconcile_expected: dict | None = None, do_publish: bool = True,
        take_snapshot: bool | None = None, run_id: str | None = None, log=print) -> int:
    """Run all stages. Returns a process exit code (see module docstring).

    ``take_snapshot=None`` (default) snapshots only a full live run — every source and
    every seed station — because a sample's basin figures are not the statewide record.
    Pass ``True``/``False`` to force it on or off."""
    run_id = run_id or snapshots.new_run_id()
    if take_snapshot is None:
        take_snapshot = mode == "live" and not sources and not sites
    log(f"run_id={run_id}")
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} sources={sources or 'all'} "
        f"sites={'all' if not sites else len(sites)}")
    n_raw = retrieve(mode=mode, fresh=fresh, sources=sources, sites=sites)
    missing = station_fetch_errors() if mode == "live" else []
    if missing:
        log(f"✗ {len(missing)} station(s) failed to fetch after retries: "
            + ", ".join(str(e.get("site_id") or e.get("url")) for e in missing))
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files — empty/failed pull; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log(f"[3/5] clean · fail_on_empty={fail_on_empty}")
    try:
        data, _prov = clean.run(sources=sources, sites=sites, fail_on_empty=fail_on_empty)
    except RuntimeError as err:  # zero rows with fail_on_empty=True → loud failure
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      rows={len(data):,} stations={data['site_id'].nunique()} → {config.CANONICAL_CSV}")
    repairs = survey_dates.summary_markdown(config.AUDIT)
    counts = survey_dates.read_summary(config.AUDIT)
    if counts:
        log(f"      snow-course survey dates (#222): {counts['values']:,} value(s) dated from "
            f"their period or left in a collision → {survey_dates.REPORT_CSV}")

    log("[4/5] audit · processed + coverage + variables + basin%normal + cross-source"
        + (" + reconcile-basin" if reconcile_expected else ""))
    summary = audit.audit_processed() + repairs
    if missing:
        summary += missing_stations_markdown(missing)
    audit.coverage_report()
    audit.variables_report()
    if mode == "live":
        fetch_medians(data, log=log)
    try:
        bpn = audit.basin_percent_normal()
    except medians.MediansUnavailable as err:
        log(f"✗ basin % of normal: skipped — {err}")
        bpn = None
    if bpn is not None and len(bpn):
        sw = bpn[bpn["basin"] == "STATEWIDE"]
        if len(sw) and sw.iloc[0]["pct_of_normal"] is not None:
            log(f"      statewide SWE: {sw.iloc[0]['pct_of_normal']:.0f}% of NRCS median "
                f"({int(sw.iloc[0]['stations'])} stations)")
        excluded = bpn.attrs.get("excluded")
        if excluded is not None:
            if len(excluded):
                log(f"      left out of basin sums: {len(excluded)} station(s): "
                    + "; ".join(f"{r.site_name} ({r.site_id}): {r.reason}"
                                for r in excluded.itertuples()))
            summary += "\n\n## Basin % of normal\n\n" + audit.excluded_markdown(excluded) + "\n"
    xs = audit.reconcile_cross_source()
    if len(xs):
        worst = xs.sort_values("agree_rate").iloc[0]
        log(f"      cross-source: {len(xs)} co-located pair(s); "
            f"worst agreement {worst['agree_rate']:.0%} ({worst['name']})")
    if take_snapshot and missing:
        # Snapshots are append-only and the first full run of a day is that day's
        # record, so a run missing stations must not freeze its basin figures (#232).
        log(f"✗ snapshot: skipped — {len(missing)} station(s) not fetched; re-run with --no-fresh")
    elif take_snapshot:
        snapshot(run_id=run_id, log=log)
    else:
        log("      snapshot: not taken (demo or partial run; see --snapshot)")
    rc = EX_OK
    if reconcile_expected and bpn is None:
        log("✗ reconcile: skipped — no basin % of normal (NRCS medians unavailable)")
        rc = EX_RECONCILE
    elif reconcile_expected:
        res = audit.reconcile_basin_pct_normal(reconcile_expected)
        bad = res[~res["match"]]
        if len(bad):
            log(f"✗ reconcile: {len(bad)} basin mismatch(es) — investigate before publishing.")
            rc = EX_RECONCILE
        else:
            log(f"      reconcile: all {len(res)} basins within tolerance ✓")

    if missing and rc == EX_OK:
        log(f"✗ partial: {len(missing)} station(s) missing; exit {EX_PARTIAL}. "
            "Re-run with --no-fresh to fetch only them.")
        rc = EX_PARTIAL

    if do_publish:
        log("[5/5] publish · finalize deliverable + summary-latest.md")
        publish(summary)
    else:
        log("[5/5] publish · skipped (--no-publish)")
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m snowpack.pipeline",
        description="Headless snowpack refresh (retrieve → audit → clean → publish).")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = fetch the AWDB API (default); demo = offline 1-station sample")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first — full rebuild (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache (idempotent re-run)")
    p.add_argument("--sources", default=None,
                   help="comma-separated source slugs (nrcs_snotel,nrcs_snowcourse); default all")
    p.add_argument("--sites", default=None,
                   help="comma-separated station ids to restrict to (triplet or bare id); default all")
    p.add_argument("--no-fail-on-empty", dest="fail_on_empty", action="store_false",
                   help="do not treat a zero-row result as a hard failure (default: fail)")
    p.add_argument("--no-publish", dest="do_publish", action="store_false",
                   help="run audit/clean but skip the publish finalize step")
    snap = p.add_mutually_exclusive_group()
    snap.add_argument("--snapshot", dest="take_snapshot", action="store_true",
                      help="force the dated basin %%-of-normal snapshot (default: full live runs only)")
    snap.add_argument("--no-snapshot", dest="take_snapshot", action="store_false",
                      help="skip the dated basin %%-of-normal snapshot")
    p.set_defaults(fresh=True, fail_on_empty=True, do_publish=True, take_snapshot=None)
    args = p.parse_args(argv)
    sources = [s.strip() for s in args.sources.split(",")] if args.sources else None
    sites = {s.strip() for s in args.sites.split(",")} if args.sites else None
    return run(mode=args.mode, fresh=args.fresh, sources=sources, sites=sites,
               fail_on_empty=args.fail_on_empty, do_publish=args.do_publish,
               take_snapshot=args.take_snapshot)


if __name__ == "__main__":
    raise SystemExit(main())
