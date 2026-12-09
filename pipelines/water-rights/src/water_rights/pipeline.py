"""Headless pipeline entrypoint — ``python -m water_rights.pipeline``.

Runs retrieve → audit-raw → clean → audit → publish without Jupyter, so CI can
refresh the dataset monthly. A thin CLI over ``fetch`` / ``audit`` / ``clean``.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live, statewide by division unless
              ``--divisions`` / ``--water-districts``) | offline fixture seed (demo)
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → net-amounts / transactions / structures CSVs + provenance
4. audit      ``audit.audit_processed``
5. publish    ``summary-latest.md``

Each live run is a dated snapshot: the vintage directory under ``data/original/``
and the ``vintage`` column are the retrieval date (UTC), so monthly refreshes can be
diffed to trace decree changes.

Exit codes
----------
0 ok · 1 clean produced zero rows · 3 retrieval produced no raw files ·
4 some partitions failed to fetch (outputs written but incomplete; see
``data/audit/fetch_errors.json``).
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from water_rights import audit, clean, config, fetch

EX_OK, EX_EMPTY, EX_NO_RAW, EX_FETCH_ERRORS = 0, 1, 3, 4

DEMO_VINTAGE = "2026-12-09"   # the date the demo fixtures were retrieved
DEMO_FIXTURES = {"dwr_netamount": "netamount_sample.json",
                 "dwr_transaction": "transaction_sample.json"}


def _seed_demo() -> None:
    """Offline smoke path: seed the trimmed real responses as one district-6
    partition per endpoint (the same minimization as a live fetch)."""
    from water_rights import privacy, provenance

    manifest = {}
    for slug, src in config.get_sources().items():
        art = next(src.discover(water_districts=[6], vintage=DEMO_VINTAGE))
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads((config.PROJECT_DIR / "tests" / "fixtures"
                              / DEMO_FIXTURES[slug]).read_text())
        art.local_path.write_text(json.dumps(privacy.minimize_payload(payload, src.fields()),
                                             separators=(",", ":")))
        manifest[str(art.local_path.relative_to(config.ORIGINAL))] = {
            "sha256": provenance.sha256_file(art.local_path), "url": art.url}
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*.json") if p.name != "manifest.json"]


def _clear_original() -> None:
    """Empty ``data/original/`` but keep the tracked ``.gitkeep``."""
    for child in config.ORIGINAL.iterdir():
        if child.name == ".gitkeep":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()


def retrieve(*, mode: str, fresh: bool, sources=None, divisions=None,
             water_districts=None) -> tuple[int, int]:
    """Stage 1. Returns ``(raw file count, fetch error count)``."""
    if fresh and config.ORIGINAL.exists():
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    errors = 0
    if mode == "live":
        fetch.fetch_all(sources=sources, divisions=divisions, water_districts=water_districts)
        errs = config.AUDIT / "fetch_errors.json"
        errors = len(json.loads(errs.read_text())) if errs.exists() else 0
    else:
        errs = config.AUDIT / "fetch_errors.json"
        if errs.exists():
            errs.unlink()
        _seed_demo()
    return len(_raw_files()), errors


def publish(summary: str) -> Path:
    out = config.AUDIT / "summary-latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(summary)
    return out


def run(*, mode: str = "live", fresh: bool = True, sources=None, divisions=None,
        water_districts=None, fail_on_empty: bool = True, do_publish: bool = True,
        log=print) -> int:
    scope = (f"districts={water_districts}" if water_districts
             else f"divisions={divisions or 'all'}")
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} sources={sources or 'all'} {scope}")
    n_raw, n_err = retrieve(mode=mode, fresh=fresh, sources=sources, divisions=divisions,
                            water_districts=water_districts)
    log(f"      {n_raw} raw page(s) under {config.ORIGINAL} · {n_err} fetch error(s)")
    if n_raw == 0:
        log("✗ retrieval produced no raw files — empty/failed pull; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log(f"[3/5] clean · fail_on_empty={fail_on_empty}")
    try:
        out = clean.run(sources=sources, fail_on_empty=fail_on_empty)
    except RuntimeError as err:
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      net-amounts={len(out['net_amounts']):,} transactions={len(out['transactions']):,} "
        f"structures={len(out['structures']):,} → {config.PROCESSED}")

    log("[4/5] audit · processed")
    summary = audit.audit_processed()

    if do_publish:
        log("[5/5] publish · summary-latest.md")
        publish(summary)
    else:
        log("[5/5] publish · skipped (--no-publish)")
    if n_err:
        log(f"✗ {n_err} partition(s) failed to fetch — the snapshot is incomplete.")
        return EX_FETCH_ERRORS
    return EX_OK


def _ints(s: str | None) -> list[int] | None:
    return [int(x) for x in s.split(",") if x.strip()] if s else None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m water_rights.pipeline",
        description="Colorado water-rights refresh (retrieve → audit → clean → publish).")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = fetch the DWR API (default); demo = offline fixture sample")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first — full rebuild (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse pages already on disk (resume a partial pull)")
    p.add_argument("--sources", default=None,
                   help="comma-separated: dwr_netamount,dwr_transaction (default both)")
    p.add_argument("--divisions", default=None,
                   help="comma-separated water divisions 1-7 (default all: statewide)")
    p.add_argument("--water-districts", default=None,
                   help="comma-separated water districts (sampling; overrides --divisions)")
    p.add_argument("--no-fail-on-empty", dest="fail_on_empty", action="store_false")
    p.add_argument("--no-publish", dest="do_publish", action="store_false")
    p.set_defaults(fresh=True, fail_on_empty=True, do_publish=True)
    a = p.parse_args(argv)
    sources = [s.strip() for s in a.sources.split(",")] if a.sources else None
    return run(mode=a.mode, fresh=a.fresh, sources=sources, divisions=_ints(a.divisions),
               water_districts=_ints(a.water_districts), fail_on_empty=a.fail_on_empty,
               do_publish=a.do_publish)


if __name__ == "__main__":
    raise SystemExit(main())
