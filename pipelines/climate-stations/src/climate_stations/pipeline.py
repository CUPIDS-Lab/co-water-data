"""Headless pipeline entrypoint — ``python -m climate_stations.pipeline``.

Runs the stages the notebook orchestrates (retrieve → audit → cleanup → publish)
without Jupyter, so CI can refresh the dataset on a schedule. A thin CLI over
``fetch`` / ``audit`` / ``clean`` — **no new data logic**; the notebook stays the
human-facing narrative, this is its automatable twin.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live) | offline 1-station demo seed (``--mode demo``)
2. audit-raw  ``audit.profile_raw``     — did the fetch return data?
3. clean      ``clean.run(fail_on_empty=…)`` → tidy CSV + provenance. The
              composite-key de-dup inside ``clean.run`` *is* the append: a full
              rebuild yields a superset plus new rows, and self-heals upstream
              revisions a pure append would miss.
4. audit      ``audit.audit_processed`` + ``coverage_report`` + ``variables_report``
              + ``network_summary``; ``reconcile`` is the optional accuracy gate.
5. publish    finalize the local deliverable + a stable-named ``summary-latest.md``.

Exit codes
----------
0 ok · 1 clean produced zero rows (layout/endpoint regression) · 2 reconcile
mismatch · 3 retrieval produced no raw files (empty/failed live pull) · 4 partial
retrieval: the fetch's circuit breaker skipped requests after DWR's daily limit
(#239; ``data/audit/fetch_errors.json`` lists them, the CSV is published but
incomplete, and ``summary-latest.md`` says so). The code follows streamflow's
(#128). Series that failed for another reason are listed in the summary too, but
do not change the exit code on their own.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from co_pipeline_core import fetch as _corefetch

from climate_stations import audit, clean, config, fetch

# Exit codes (documented above; the workflow keys its failure handling off these).
EX_OK, EX_EMPTY, EX_RECONCILE, EX_NO_RAW, EX_PARTIAL = 0, 1, 2, 3, 4

DEMO_MEAS = "Precip"     # the demo measType (a fixture seeds it offline)


def _seed_demo() -> None:
    """Offline smoke path: seed one fixture so ``clean`` has something to do (mirrors
    the notebook's demo cell). No network — lets CI exercise the whole retrieve→
    publish flow on every PR without hitting the live API. The fixture's ``stationNum``
    is rewritten to the first seed station so site_id / name / network all resolve
    coherently against ``stations.csv`` (the parser reads site_id from the response)."""
    import pandas as pd
    registry = config.get_sources()
    fx = config.PROJECT_DIR / "tests" / "fixtures" / "cdss_climate_precip_sample.json"
    demo_site = str(pd.read_csv(config.STATIONS_CSV, dtype=str)["site_id"].iloc[0])
    art = next(a for a in registry["cdss_climate"].discover(
        sites={demo_site}, meas_types={DEMO_MEAS}))
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.loads(fx.read_text())
    for row in payload.get("ResultList", []):
        row["stationNum"] = int(demo_site)
    art.local_path.write_text(json.dumps(payload))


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
             sites: set[str] | None, meas_types: set[str] | None) -> int:
    """Stage 1. ``fresh`` clears ``data/original/`` first (full rebuild) so the CSV
    reflects exactly this run. Returns the raw-file count afterwards."""
    if fresh and config.ORIGINAL.exists():
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        fetch.fetch_all(sources=sources, sites=sites, meas_types=meas_types)
    else:
        _seed_demo()
    return len(_raw_files())


def fetch_gaps() -> dict:
    """What ``fetch_errors.json`` says the retrieval missed, per source: requests that
    failed, and requests skipped after the daily limit tripped the breaker."""
    path = config.AUDIT / "fetch_errors.json"
    errors = json.loads(path.read_text()) if path.exists() else []
    out: dict[str, dict[str, int]] = {}
    for e in errors:
        src = out.setdefault(e.get("source") or "?", {"failed": 0, "skipped": 0})
        if _corefetch.is_skip_entry(e):
            src["skipped"] += len(e.get("skipped") or [])
        else:
            src["failed"] += 1
    return out


def retrieval_section(gaps: dict) -> str:
    """The summary's account of an incomplete retrieval (empty when complete)."""
    if not gaps:
        return ""
    skipped = sum(g["skipped"] for g in gaps.values())
    L = ["", "## ⚠️ Incomplete retrieval", "",
         ("Some (station, measType) series are missing from this CSV "
          "(`data/audit/fetch_errors.json`)"
          + ("; requests were skipped after DWR's daily limit, so the run exits 4."
             if skipped else ".")), "",
         "| source | failed | skipped after the daily limit |", "|---|--:|--:|"]
    L += [f"| {s} | {g['failed']} | {g['skipped']} |" for s, g in sorted(gaps.items())]
    return "\n".join(L) + "\n"


def publish(summary: str) -> Path:
    """Stage 5 (local). Finalize a stable-named summary the CI surfaces in the run
    and uploads as an artifact. External publication to Datasette / Dataverse is
    roadmap (see README) — wired in the workflow, not here."""
    out = config.AUDIT / "summary-latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(summary)
    return out


def run(*, mode: str = "live", fresh: bool = True, sources: list[str] | None = None,
        sites: set[str] | None = None, meas_types: set[str] | None = None,
        fail_on_empty: bool = True, reconcile_expected: dict | None = None,
        do_publish: bool = True, log=print) -> int:
    """Run all stages. Returns a process exit code (see module docstring)."""
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} sources={sources or 'all'} "
        f"sites={'all' if not sites else len(sites)} "
        f"meas_types={'all' if not meas_types else ','.join(sorted(meas_types))}")
    n_raw = retrieve(mode=mode, fresh=fresh, sources=sources, sites=sites, meas_types=meas_types)
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files — empty/failed pull; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log(f"[3/5] clean · fail_on_empty={fail_on_empty}")
    try:
        data, _prov = clean.run(sources=sources, sites=sites, meas_types=meas_types,
                                fail_on_empty=fail_on_empty)
    except RuntimeError as err:  # zero rows with fail_on_empty=True → loud failure
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      rows={len(data):,} stations={data['site_id'].nunique()} "
        f"variables={data['variable'].nunique()} → {config.CANONICAL_CSV}")

    log("[4/5] audit · processed + coverage + variables + network"
        + (" + reconcile" if reconcile_expected else ""))
    summary = audit.audit_processed()
    audit.coverage_report()
    audit.variables_report()
    ns = audit.network_summary()
    if len(ns):
        top = ns.iloc[0]
        log(f"      networks: {len(ns)} ({', '.join(ns['network'])}); "
            f"largest {top['network']} ({top['stations']} stations)")
    rc = EX_OK
    gaps = fetch_gaps() if mode == "live" else {}
    if gaps:
        summary += retrieval_section(gaps)
        skipped = sum(g["skipped"] for g in gaps.values())
        failed = sum(g["failed"] for g in gaps.values())
        if skipped:
            log(f"✗ partial retrieval: {skipped} request(s) skipped after DWR's daily limit, "
                f"{failed} failed (data/audit/fetch_errors.json)")
            rc = EX_PARTIAL
        else:
            log(f"      {failed} request(s) failed (data/audit/fetch_errors.json)")
    if reconcile_expected:
        res = audit.reconcile(reconcile_expected)
        bad = res[~res["match"]]
        if len(bad):
            log(f"✗ reconcile: {len(bad)} mismatch(es) — investigate before publishing.")
            rc = EX_RECONCILE
        else:
            log(f"      reconcile: all {len(res)} within tolerance ✓")

    if do_publish:
        log("[5/5] publish · finalize deliverable + summary-latest.md")
        publish(summary)
    else:
        log("[5/5] publish · skipped (--no-publish)")
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m climate_stations.pipeline",
        description="Headless climate-station refresh (retrieve → audit → clean → publish).")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = fetch the API (default); demo = offline 1-station sample")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first — full rebuild (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache (idempotent re-run)")
    p.add_argument("--sites", default=None,
                   help="comma-separated site_ids (stationNum) to restrict to; default all in seed")
    p.add_argument("--meas-types", default=None,
                   help="comma-separated CDSS measTypes (e.g. Precip,SnowSWE); default all 12")
    p.add_argument("--no-fail-on-empty", dest="fail_on_empty", action="store_false",
                   help="do not treat a zero-row result as a hard failure (default: fail)")
    p.add_argument("--no-publish", dest="do_publish", action="store_false",
                   help="run audit/clean but skip the publish finalize step")
    p.set_defaults(fresh=True, fail_on_empty=True, do_publish=True)
    args = p.parse_args(argv)
    sites = {s.strip() for s in args.sites.split(",")} if args.sites else None
    meas_types = {s.strip() for s in args.meas_types.split(",")} if args.meas_types else None
    return run(mode=args.mode, fresh=args.fresh, sites=sites, meas_types=meas_types,
               fail_on_empty=args.fail_on_empty, do_publish=args.do_publish)


if __name__ == "__main__":
    raise SystemExit(main())
