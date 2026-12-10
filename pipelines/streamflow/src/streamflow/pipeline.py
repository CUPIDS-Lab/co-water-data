"""Headless pipeline entrypoint — ``python -m streamflow.pipeline``.

Runs the four stages the notebook orchestrates (retrieve → audit → cleanup →
publish) without Jupyter, so CI can refresh the dataset on a schedule. This is a
thin CLI over ``fetch`` / ``audit`` / ``clean`` — **no new data logic**; the
notebook stays the human-facing narrative, this is its automatable twin.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live) | offline 1-gage demo seed (``--mode demo``)
2. audit-raw  ``audit.profile_raw``     — did the fetch return data?
3. clean      ``clean.run(fail_on_empty=…)`` → tidy CSV + provenance. The
              composite-key de-dup inside ``clean.run`` *is* the append: a full
              rebuild yields a superset of last month plus new rows, and self-heals
              upstream revisions/backfills a pure append would miss.
4. audit      ``audit.audit_processed`` + ``coverage_report`` + ``variables_report``
              + ``reconcile_cross_source`` (USGS↔DWR same-gage agreement);
              ``reconcile`` is the optional accuracy gate vs. agency published flow.
5. publish    finalize the local deliverable + a stable-named ``summary-latest.md``.

Refresh tiers (#76)
-------------------
The seed lists every Colorado gage with a daily-discharge record; ``--tier``
picks which in-scope gages a run pulls when ``--sites`` is not given:
``active`` (default; the monthly refresh -> ``streamflow.csv``), ``discontinued``
(the one-off frozen historical extract -> ``streamflow-discontinued.csv``) or
``all`` (-> ``streamflow-all.csv``). ``--sites`` names gages explicitly, whatever
their scope or tier, and writes the tier's file.

Exit codes
----------
0 ok · 1 clean produced zero rows (layout/endpoint regression) · 2 reconcile
mismatch · 3 retrieval produced no raw files (empty/failed live pull) · 4 the
retrieval was partial: a series failed or a source was skipped after its daily
limit (``data/audit/fetch_errors.json``; the CSV is published but incomplete, and
``summary-latest.md`` says so). Before #128 a partial pull exited 0, so a monthly
refresh that lost three quarters of the DWR series looked green. 5 the history
base (``--base``) is missing, or ends before the window starts, so the merged CSV
would have a gap.

Monthly refresh: a recent window merged onto the history (#128)
---------------------------------------------------------------
The keyed DWR daily limit cannot carry the full DWR history in one run. So the
full history is pulled once over several keyed days (``--sources dwr_cdss
--division N --no-fresh``, resumable; see the README), and each monthly run pulls
only ``--recent`` (from the start of the previous water year) and merges it onto
the deposited history with ``--base`` (``streamflow.history``: the run's row wins
on the composite key).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from co_pipeline_core import fetch as _corefetch

from streamflow import audit, clean, config, fetch, history

# Exit codes (documented above; the workflow keys its failure handling off these).
EX_OK, EX_EMPTY, EX_RECONCILE, EX_NO_RAW, EX_PARTIAL, EX_BASE = 0, 1, 2, 3, 4, 5

DEMO_SITE = "09095500"  # Colorado River near Cameo — the demo gage (must exist in sites.csv)


def _seed_demo(since: _dt.date | None = None) -> None:
    """Offline smoke path: seed one USGS fixture so ``clean`` has something to do
    (mirrors the notebook's demo cell). No network — lets CI exercise the whole
    retrieve→publish flow on every PR without hitting the live APIs."""
    registry = config.get_sources()
    fx = config.PROJECT_DIR / "tests" / "fixtures" / "usgs_waterdata_sample.json"
    art = next(a for a in registry["usgs_nwis"].discover(sites={DEMO_SITE}, since=since))
    art.local_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(fx, art.local_path)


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
             sites: set[str] | None, tier: str = "active", since: _dt.date | None = None,
             divisions: set[str] | None = None) -> int:
    """Stage 1. ``fresh`` clears ``data/original/`` first (full rebuild) so the
    CSV reflects exactly this run. Returns the raw-file count afterwards."""
    if fresh and config.ORIGINAL.exists():
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        fetch.fetch_all(sources=sources, sites=sites, tier=tier, since=since,
                        divisions=divisions)
    else:
        _seed_demo(since)
    return len(_raw_files())


def fetch_gaps() -> dict:
    """What ``fetch_errors.json`` says the retrieval missed: failed series and series
    skipped after a source's daily limit, per source."""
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
    L = ["", "## ⚠️ Incomplete retrieval", "",
         ("Some series are missing from this CSV (`data/audit/fetch_errors.json`); "
          "the run exits 4."), "", "| source | failed | skipped after the daily limit |",
         "|---|--:|--:|"]
    L += [f"| {s} | {g['failed']} | {g['skipped']} |" for s, g in sorted(gaps.items())]
    return "\n".join(L) + "\n"


def publish(summary: str, tier: str = "active") -> Path:
    """Stage 5 (local). Finalize a stable-named summary the CI surfaces in the run
    and uploads as an artifact. External publication to **Dataverse** is wired in
    the workflow, not here (see ``.github/workflows`` and ``dataverse/``)."""
    out = config.AUDIT / ("summary-latest.md" if tier == "active" else f"summary-latest-{tier}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(summary)
    return out


def run(*, mode: str = "live", fresh: bool = True, sources: list[str] | None = None,
        sites: set[str] | None = None, fail_on_empty: bool = True,
        reconcile_expected: dict | None = None, do_publish: bool = True, log=print,
        tier: str = "active", since: _dt.date | None = None,
        divisions: set[str] | None = None, base: Path | None = None,
        base_provenance: Path | None = None) -> int:
    """Run all stages. Returns a process exit code (see module docstring).

    ``since`` pulls a window instead of the full period of record; ``base`` merges
    the run onto a history CSV (and ``base_provenance`` onto its provenance)."""
    csv, prov_csv = config.outputs_for(tier)
    for path in (base, base_provenance):
        if path and not Path(path).is_file():
            log(f"✗ history base not found: {path}")
            return EX_BASE
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} sources={sources or 'all'} "
        f"sites={'tier ' + tier if not sites else len(sites)}"
        + (f" since={since}" if since else "")
        + (f" divisions={','.join(sorted(divisions))}" if divisions else ""))
    n_raw = retrieve(mode=mode, fresh=fresh, sources=sources, sites=sites, tier=tier,
                     since=since, divisions=divisions)
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files — empty/failed pull; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log(f"[3/5] clean · fail_on_empty={fail_on_empty}")
    try:
        data, _prov = clean.run(sources=sources, sites=sites, fail_on_empty=fail_on_empty,
                                tier=tier, canonical_csv=csv, provenance_csv=prov_csv,
                                since=since, divisions=divisions)
    except RuntimeError as err:  # zero rows with fail_on_empty=True → loud failure
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      rows={len(data):,} gages={data['site_id'].nunique()} → {csv}")
    # The audits re-read the CSV; holding the cleaned frame too raised the peak from
    # about 4.9 to 6.5 GB on a 7.6M-row pull (#128). Release it first.
    del data, _prov
    merge_note, gap = "", {}
    if base:
        stats = history.merge_onto_base(csv, Path(base))
        if base_provenance:
            history.merge_provenance(prov_csv, Path(base_provenance))
        pulled = sources or list(config.get_sources())
        gap = history.gaps(stats["base_last"], since, pulled) if since else {}
        merge_note = history.section(stats, Path(base), since, gap)
        log(f"      merged onto {base}: {stats['base_rows']:,} base + {stats['current_rows']:,} "
            f"run rows, {stats['replaced']:,} replaced → {stats['rows']:,} rows")
    elif since:
        merge_note = ("\n## Window only (#128)\n\nThis CSV holds only the values from "
                      f"{since.isoformat()}: no history base (`--base`) was given, so it is "
                      "not the full record.\n")
        log(f"      no --base: the CSV holds only the window from {since}")

    log("[4/5] audit · processed + coverage + variables + cross-source"
        + (" + reconcile" if reconcile_expected else ""))
    summary = audit.audit_processed(csv) + merge_note
    audit.coverage_report(csv)
    audit.variables_report(csv)
    xs = audit.reconcile_cross_source(csv=csv)
    if len(xs):
        worst = xs.sort_values("agree_rate").iloc[0]
        log(f"      cross-source: {len(xs)} paired gage(s); "
            f"worst agreement {worst['agree_rate']:.0%} ({worst['usgs_site_no']})")
    rc = EX_OK
    gaps = fetch_gaps() if mode == "live" else {}
    if gaps:
        missing = sum(g["failed"] + g["skipped"] for g in gaps.values())
        log(f"✗ partial retrieval: {missing} series missing (data/audit/fetch_errors.json)")
        summary += retrieval_section(gaps)
        rc = EX_PARTIAL
    if gap:
        log(f"✗ the history base ends before the window for {', '.join(gap)} — see the summary")
        rc = EX_BASE
    if reconcile_expected:
        res = audit.reconcile(reconcile_expected, csv=csv)
        bad = res[~res["match"]]
        if len(bad):
            log(f"✗ reconcile: {len(bad)} mismatch(es) — investigate before publishing.")
            rc = EX_RECONCILE
        else:
            log(f"      reconcile: all {len(res)} within tolerance ✓")

    if do_publish:
        log("[5/5] publish · finalize deliverable + summary-latest.md")
        publish(summary, tier)
    else:
        log("[5/5] publish · skipped (--no-publish)")
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m streamflow.pipeline",
        description="Headless streamflow refresh (retrieve → audit → clean → publish).")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = fetch the APIs (default); demo = offline 1-gage sample")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first — full rebuild (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache (idempotent re-run)")
    p.add_argument("--sources", default=None,
                   help="comma-separated source slugs (usgs_nwis,dwr_cdss); default all")
    p.add_argument("--sites", default=None,
                   help="comma-separated site_ids or USGS site numbers (the sampling hook; "
                        "overrides --tier's gage selection)")
    p.add_argument("--tier", choices=["active", "discontinued", "all"], default="active",
                   help="in-scope gages to pull: active (default; the monthly refresh), "
                        "discontinued (the one-off historical extract) or all")
    window = p.add_mutually_exclusive_group()
    window.add_argument("--recent", action="store_true",
                        help="pull only the recent window: from the start of the previous "
                             "water year (the monthly refresh, #128)")
    window.add_argument("--since", type=_dt.date.fromisoformat, default=None,
                        help="pull only from this date (YYYY-MM-DD) instead of the full record")
    p.add_argument("--division", default=None,
                   help="comma-separated DWR water divisions (1-7); selects DWR stations "
                        "only, so pair it with --sources dwr_cdss (the backfill batches)")
    p.add_argument("--base", type=Path, default=None,
                   help="history CSV to merge this run onto; the run's row wins on "
                        "(source, site_id, datetime, variable)")
    p.add_argument("--base-provenance", type=Path, default=None,
                   help="the history's provenance CSV, carried into this run's provenance")
    p.add_argument("--no-fail-on-empty", dest="fail_on_empty", action="store_false",
                   help="do not treat a zero-row result as a hard failure (default: fail)")
    p.add_argument("--no-publish", dest="do_publish", action="store_false",
                   help="run audit/clean but skip the publish finalize step")
    p.set_defaults(fresh=True, fail_on_empty=True, do_publish=True)
    args = p.parse_args(argv)
    sources = [s.strip() for s in args.sources.split(",")] if args.sources else None
    sites = {s.strip() for s in args.sites.split(",")} if args.sites else None
    divisions = {d.strip() for d in args.division.split(",")} if args.division else None
    since = history.recent_start(_dt.datetime.now(_dt.UTC).date()) if args.recent else args.since
    return run(mode=args.mode, fresh=args.fresh, sources=sources, sites=sites,
               fail_on_empty=args.fail_on_empty, do_publish=args.do_publish, tier=args.tier,
               since=since, divisions=divisions, base=args.base,
               base_provenance=args.base_provenance)


if __name__ == "__main__":
    raise SystemExit(main())
