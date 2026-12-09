"""Headless pipeline entrypoint — ``python -m irrigated_lands.pipeline``.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live: five zips from the DNR file server, about
              1.2 GB, streamed to a temp dir outside the repo, hashed, extracted,
              deleted; no key) and ``parcel_uses.fetch_all`` (Divisions 4-7 from DWR
              REST, about 42 calls; ``CDSS_API_KEY`` optional) | offline fixtures
              (``--mode demo``)
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → irrigated_parcels.csv, irrigated_acres.csv,
              gis_archive.csv, parcel_uses.csv, parcel_use_acres.csv, provenance.csv
              (every row stamped with ``run_id``)
4. audit      archive, coverage, consistency, REST pull and cross-check, fields left
              unread (informational)
5. publish    ``summary-latest.md`` + the dated snapshot pair when some zip's
              sha256 changed (live runs; or ``--snapshot``), append-only under
              ``data/processed/snapshots/``

Exit codes
----------
0 ok · 1 a table is missing or failed to build · 3 retrieval produced no raw files
"""
from __future__ import annotations

import argparse
import datetime as _dt
import shutil
from pathlib import Path

from co_pipeline_core.provenance import sha256_file

from irrigated_lands import audit, clean, config, fetch, parcel_uses, schema, snapshots, sources

EX_OK, EX_EMPTY, EX_NO_RAW = 0, 1, 3

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures" / "gis"
REST_FIXTURES = config.PROJECT_DIR / "tests" / "fixtures" / "rest"
#: what the demo records as the fixtures' Last-Modified (Division 1's real one)
FIXTURE_LAST_MODIFIED = "2026-01-22T19:33:24Z"


def _seed_demo() -> None:
    """Offline smoke path: run the trimmed real geodatabases through the same extract."""
    manifest = {}
    for art in sources.discover():
        fx = FIXTURES / art.file
        if not fx.exists():
            continue
        info = {"bytes": fx.stat().st_size, "sha256": sha256_file(fx),
                "last_modified": FIXTURE_LAST_MODIFIED}
        manifest[art.name] = fetch.archive_zip(art, fx, info, "fixture")
    fetch.write_manifest(manifest)
    parcel_uses.seed_demo(REST_FIXTURES)


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*") if p.is_file() and p.name != ".gitkeep"]


def _clear(directory: Path) -> None:
    """Empty a data directory but keep ``.gitkeep`` and the committed snapshots."""
    if not directory.exists():
        return
    for child in directory.iterdir():
        if child.name == ".gitkeep" or child == config.SNAPSHOTS:
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def retrieve(*, mode: str, fresh: bool) -> int:
    if fresh:
        _clear(config.ORIGINAL)
        _clear(config.PROCESSED)
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        fetch.fetch_all()
        parcel_uses.fetch_all()
    else:
        _seed_demo()
    return len(_raw_files())


def run(*, mode: str = "live", fresh: bool = True, snapshot: bool | None = None,
        snapshot_date: str | None = None, log=print) -> int:
    """Run all stages; return a process exit code (see the module docstring).

    ``snapshot`` (default: on in live mode, off in demo mode) writes the dated pair
    when some zip's sha256 differs from the latest committed snapshot. An existing
    snapshot for the date is kept, not replaced.
    """
    if snapshot is None:
        snapshot = mode == "live"
    snapshot_date = snapshot_date or _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d")
    run_id = snapshots.new_run_id()

    log(f"[1/5] retrieve · mode={mode} fresh={fresh}")
    n_raw = retrieve(mode=mode, fresh=fresh)
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log("[3/5] clean · parcels, acreage summary, archive record")
    frames = clean.run(run_id=run_id)
    missing = [t for t in schema.TABLES if t not in frames]
    log(f"      {len(frames)} table(s) → {config.PROCESSED}"
        + (f"; missing/failed: {', '.join(missing)}" if missing else ""))

    changed: list[str] | None = None
    note = ""
    if "gis_archive" in frames:
        changed = snapshots.changed(frames["gis_archive"])
    if snapshot and not missing:
        if changed:
            try:
                paths = snapshots.write_pair(frames["gis_archive"], frames["irrigated_acres"],
                                             snapshot_date)
                note = "wrote " + ", ".join(f"`{p.name}`" for p in paths)
            except snapshots.SnapshotExistsError as err:
                note = f"kept the existing snapshot ({err})"
        else:
            note = "no zip changed since the latest snapshot; none written"
        log(f"      snapshot: {note}")

    log("[4/5] audit · archive, coverage, consistency, REST cross-check, fields left unread")
    text = audit.summary(frames, changed=changed, snapshot_note=note)

    log("[5/5] publish · summary-latest.md")
    (config.AUDIT / "summary-latest.md").write_text(text)
    return EX_EMPTY if missing else EX_OK


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m irrigated_lands.pipeline",
                                description="Colorado irrigated lands archive refresh.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = the DNR file server and DWR REST (default); "
                        "demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default; "
                            "committed snapshots are kept)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="keep data/original (a live run re-downloads every zip anyway)")
    snap = p.add_mutually_exclusive_group()
    snap.add_argument("--snapshot", dest="snapshot", action="store_true", default=None,
                      help="write the dated pair if a zip changed (default in live mode)")
    snap.add_argument("--no-snapshot", dest="snapshot", action="store_false",
                      help="skip the snapshot")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    return run(mode=a.mode, fresh=a.fresh, snapshot=a.snapshot)


if __name__ == "__main__":
    raise SystemExit(main())
