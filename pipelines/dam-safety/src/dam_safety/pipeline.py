"""Headless pipeline entrypoint — ``python -m dam_safety.pipeline``.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live: 3 DWR REST calls + data.colorado.gov + the
              USACE NID national CSV, no API key) | offline fixtures (``--mode demo``)
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → dams.csv, livestock_erosion_dams.csv, design_review.csv,
              provenance.csv (every row stamped with ``run_id``)
4. audit      risk flags, harmonization, design review vs inventory, the NID
              cross-check (#146) → ``data/audit/nid_crosscheck.csv`` (informational)
5. publish    ``summary-latest.md`` + the dated design-review snapshot (live runs; or
              ``--snapshot``), append-only under ``data/processed/snapshots/``

Exit codes
----------
0 ok · 1 a table is missing or failed to parse · 3 retrieval produced no raw files
"""
from __future__ import annotations

import argparse
import datetime as _dt
import shutil
from pathlib import Path

import pandas as pd

from dam_safety import audit, clean, config, fetch, nid, schema, snapshots, sources

EX_OK, EX_EMPTY, EX_NO_RAW = 0, 1, 3

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"


def _seed_demo() -> None:
    """Offline smoke path: copy the trimmed real responses into ``data/original/``."""
    manifest = {}
    for art in sources.discover():
        fx = FIXTURES / ("socrata" if art.source == sources.SOCRATA else "rest") / art.local_path.name
        if not fx.exists():
            continue
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fx, art.local_path)
        extra = {"rows_updated_at": "2026-12-08T07:03:56Z"} if art.source == sources.SOCRATA else {}
        fetch.record(manifest, art, "fixture", extra)
    # The NID cross-check (#146): the trimmed national CSV goes through the same
    # Colorado / person-free extraction as a live run.
    updated, rows = nid.extract(nid.demo_lines(FIXTURES / "nid" / "nation_trimmed.csv"))
    nid.raw_path().parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=nid.NID_COLUMNS).to_csv(nid.raw_path(), index=False)
    manifest[str(nid.raw_path().relative_to(config.ORIGINAL))] = {
        "name": "nid_colorado", "source": "usace_nid", "url": nid.NID_URL,
        "retrieved_at": "fixture", "nid_data_last_updated": updated}
    fetch.write_manifest(manifest)


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*.json") if p.name != "manifest.json"]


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
    else:
        _seed_demo()
    return len(_raw_files())


def run(*, mode: str = "live", fresh: bool = True, snapshot: bool | None = None,
        snapshot_date: str | None = None, log=print) -> int:
    """Run all stages; return a process exit code (see the module docstring).

    ``snapshot`` (default: on in live mode, off in demo mode) writes the dated
    design-review snapshot. An existing snapshot for the date is kept, not replaced.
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

    log("[3/5] clean · dams, livestock/erosion dams, design review")
    frames = clean.run(run_id=run_id, snapshot_date=snapshot_date)
    missing = [t for t in schema.TABLES if t not in frames]
    log(f"      {len(frames)} table(s) → {config.PROCESSED}"
        + (f"; missing/failed: {', '.join(missing)}" if missing else ""))

    note = ""
    if snapshot and "design_review" in frames:
        try:
            path = snapshots.write_snapshot(frames["design_review"], snapshot_date)
            note = f"wrote `{path.name}` ({len(frames['design_review'])} rows)"
        except snapshots.SnapshotExistsError as err:
            note = f"kept the existing snapshot ({err})"
        log(f"      snapshot: {note}")

    log("[4/5] audit · risk flags, harmonization, design review")
    text = audit.summary(frames, note)

    log("[5/5] publish · summary-latest.md")
    (config.AUDIT / "summary-latest.md").write_text(text)
    return EX_EMPTY if missing else EX_OK


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dam_safety.pipeline",
                                description="DWR dam safety refresh.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = DWR REST + data.colorado.gov (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default; "
                            "committed snapshots are kept)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache")
    snap = p.add_mutually_exclusive_group()
    snap.add_argument("--snapshot", dest="snapshot", action="store_true", default=None,
                      help="write the dated design-review snapshot (default in live mode)")
    snap.add_argument("--no-snapshot", dest="snapshot", action="store_false",
                      help="skip the snapshot")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    return run(mode=a.mode, fresh=a.fresh, snapshot=a.snapshot)


if __name__ == "__main__":
    raise SystemExit(main())
