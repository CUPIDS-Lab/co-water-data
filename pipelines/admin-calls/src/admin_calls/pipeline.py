"""Headless pipeline entrypoint — ``python -m admin_calls.pipeline``.

Runs the stages the notebook orchestrates (retrieve → audit → clean → publish)
without Jupyter, so CI can refresh the dataset on a schedule. A thin CLI over
``fetch`` / ``audit`` / ``clean`` — no new data logic.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live: two requests, history + active list) |
              offline fixtures (``--mode demo``)
2. audit-raw  ``audit.profile_raw`` + ``audit.active_consistency``
3. clean      ``clean.run(fail_on_empty=…)`` → ``admin-calls.csv`` + provenance
4. audit      ``audit.audit_processed`` + ``calls_per_year`` + ``variables_report``
              + ``archive_report``
5. publish    finalize the local deliverable + a stable-named ``summary-latest.md``

The daily snapshot of the active list is a separate entrypoint
(``python -m admin_calls.archive``), run by ``.github/workflows/daily-active-calls-archive.yml``.
``--archive`` here also takes today's snapshot after a live run.

Exit codes
----------
0 ok · 1 clean produced zero rows · 3 retrieval produced no raw files.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from admin_calls import archive, audit, clean, config, fetch

EX_OK, EX_EMPTY, EX_NO_RAW = 0, 1, 3

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"


def _seed_demo() -> None:
    """Offline smoke path: copy the two trimmed real responses into the paths
    ``discover`` expects, so ``clean`` has something to do without the network."""
    for slug, src in config.get_sources().items():
        art = next(src.discover())
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / f"{slug}_sample.json", art.local_path)


def _demo_archive(log) -> None:
    """Exercise the snapshot code path offline, into a throwaway directory (a demo
    must never write into the committed archive)."""
    fx = FIXTURES / "dwr_calls_active_sample.json"
    raw = fx.read_bytes()
    df = archive.build_snapshot(json.loads(raw), raw=raw, date="2026-12-08", run="demo",
                                retrieved_at="2026-12-08T23:12:50-07:00")
    with tempfile.TemporaryDirectory() as tmp:
        out = archive.write_snapshot(df, archive.snapshot_path("2026-12-08", Path(tmp)))
        log(f"      demo snapshot: {len(df)} active call(s) → {out.name} (throwaway dir)")


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*.json") if p.name != "manifest.json"]


def _clear_original() -> None:
    """Empty ``data/original/`` for a fresh run, keeping the tracked ``.gitkeep``."""
    for child in config.ORIGINAL.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def retrieve(*, mode: str, fresh: bool, sources: list[str] | None) -> int:
    if fresh and config.ORIGINAL.exists():
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        fetch.fetch_all(sources=sources)
    else:
        _seed_demo()
    return len(_raw_files())


def publish(summary: str) -> Path:
    out = config.AUDIT / "summary-latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(summary)
    return out


def run(*, mode: str = "live", fresh: bool = True, sources: list[str] | None = None,
        fail_on_empty: bool = True, do_publish: bool = True, do_archive: bool = False,
        log=print) -> int:
    """Run all stages. Returns a process exit code (see module docstring)."""
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} sources={sources or 'all'}")
    n_raw = retrieve(mode=mode, fresh=fresh, sources=sources)
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files — empty/failed pull; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw + active_consistency")
    audit.profile_raw()
    cons = audit.active_consistency()
    if cons:
        log(f"      active list {cons['active']} · unreleased in history "
            f"{cons['unreleased_in_history']} · only-active {len(cons['only_active'])} · "
            f"only-history {len(cons['only_history'])}")

    log(f"[3/5] clean · fail_on_empty={fail_on_empty}")
    try:
        data, _prov = clean.run(sources=sources, fail_on_empty=fail_on_empty)
    except RuntimeError as err:
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      calls={len(data):,} active={int(data['is_active'].sum()) if len(data) else 0} "
        f"→ {config.CANONICAL_CSV}")

    log("[4/5] audit · processed + calls-per-year + variables + archive")
    summary = audit.audit_processed()
    audit.calls_per_year()
    audit.variables_report()
    rep = audit.archive_report()
    log(f"      archive: {rep['snapshots']} snapshot(s) {rep['first'] or ''}→{rep['last'] or ''}"
        f"; {len(rep['missing_days'])} missing day(s)")

    if mode == "demo":
        _demo_archive(log)
    elif do_archive:
        archive.archive_active(log=lambda m: log("      " + m))

    if do_publish:
        log("[5/5] publish · finalize deliverable + summary-latest.md")
        publish(summary)
    else:
        log("[5/5] publish · skipped (--no-publish)")
    return EX_OK


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m admin_calls.pipeline",
        description="Headless administrative-calls refresh (retrieve → audit → clean → publish).")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = fetch the DWR API (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first — full rebuild (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache")
    p.add_argument("--sources", default=None,
                   help="comma-separated slugs (dwr_calls_historical,dwr_calls_active)")
    p.add_argument("--archive", dest="do_archive", action="store_true",
                   help="live mode: also archive today's active-calls snapshot")
    p.add_argument("--no-fail-on-empty", dest="fail_on_empty", action="store_false")
    p.add_argument("--no-publish", dest="do_publish", action="store_false")
    p.set_defaults(fresh=True, fail_on_empty=True, do_publish=True, do_archive=False)
    args = p.parse_args(argv)
    sources = [s.strip() for s in args.sources.split(",")] if args.sources else None
    return run(mode=args.mode, fresh=args.fresh, sources=sources,
               fail_on_empty=args.fail_on_empty, do_publish=args.do_publish,
               do_archive=args.do_archive)


if __name__ == "__main__":
    raise SystemExit(main())
