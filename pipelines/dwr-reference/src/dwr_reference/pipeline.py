"""Headless pipeline entrypoint — ``python -m dwr_reference.pipeline``.

Stages
------
1. retrieve   ``fetch.fetch_all`` (live: 16 REST calls + 4 zips, no API key) |
              offline fixtures (``--mode demo``)
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → one CSV per table + provenance + manifest
4. audit      join integrity (gating) · boundaries vs REST · version check vs the
              committed lookups in ``data/lookups/``
5. publish    ``summary-latest.md`` (and, with ``--update-lookups``, rewrite the
              committed lookups — what ``scripts/build_reference_seed.py`` runs)

Exit codes
----------
0 ok · 1 a table is missing or failed to parse · 2 join-integrity failure ·
3 retrieval produced no raw files · 4 live tables differ from the committed lookups
(the version check: review the diff, then regenerate with the seed builder).
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from dwr_reference import audit, clean, config, fetch, schema, seed, sources

EX_OK, EX_EMPTY, EX_INTEGRITY, EX_NO_RAW, EX_CHANGED = 0, 1, 2, 3, 4

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"


def _seed_demo() -> None:
    """Offline smoke path: copy the trimmed real responses into ``data/original/``.

    REST fixtures are the live responses (the stream network trimmed to a closed
    set of tributary chains); GIS fixtures are the real zips with only the ``.dbf``
    attribute table and ``.prj`` kept (no geometry)."""
    manifest = {}
    for art in sources.discover():
        sub = "rest" if art.source == sources.REST else "gis"
        fx = FIXTURES / sub / art.local_path.name
        if not fx.exists():
            continue
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fx, art.local_path)
        fetch.record(manifest, art, "fixture")
    fetch.write_manifest(manifest)


def _raw_files() -> list[Path]:
    if not config.ORIGINAL.exists():
        return []
    return [p for p in config.ORIGINAL.rglob("*")
            if p.is_file() and p.suffix in (".json", ".zip") and p.name != "manifest.json"]


def _clear(directory: Path) -> None:
    """Empty a data directory but keep its tracked ``.gitkeep``."""
    if not directory.exists():
        return
    for child in directory.iterdir():
        if child.name == ".gitkeep":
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


def run(*, mode: str = "live", fresh: bool = True, update_lookups: bool = False,
        version_gate: bool | None = None, log=print) -> int:
    """Run all stages; return a process exit code (see the module docstring).

    ``version_gate`` (default: on in live mode, off in demo mode, whose fixtures are
    trimmed) turns a difference from the committed lookups into exit 4.
    """
    if version_gate is None:
        version_gate = mode == "live" and not update_lookups
    if update_lookups and mode != "live":
        log("✗ --update-lookups needs --mode live (demo fixtures are trimmed).")
        return EX_EMPTY

    log(f"[1/5] retrieve · mode={mode} fresh={fresh}")
    n_raw = retrieve(mode=mode, fresh=fresh)
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log("[3/5] clean · one CSV per table")
    frames = clean.run()
    missing = [t for t in schema.ALL_TABLES if t not in frames]
    log(f"      {len(frames)} table(s) → {config.PROCESSED}"
        + (f"; missing/failed: {', '.join(missing)}" if missing else ""))

    log("[4/5] audit · integrity + boundaries vs REST + version check")
    checks = audit.integrity(frames)
    recon = audit.reconcile_boundaries(frames)
    versions = audit.version_check()
    text = audit.summary(frames, checks, recon, versions)
    changed = [v["table"] for v in versions if v["status"] == "changed"]
    for c in checks:
        log(f"      {'ok  ' if c['ok'] else 'FAIL'} {c['check']}")
    for r in recon:
        log(f"      {'same' if r['ok'] else 'diff'} {r['check']}: REST {r['rest']} · GIS {r['gis']}")
    log(f"      version check: {len(changed)} table(s) changed"
        + (f" ({', '.join(changed)})" if changed else ""))

    rc = EX_OK
    if missing:
        rc = EX_EMPTY
    elif not all(c["ok"] for c in checks):
        rc = EX_INTEGRITY
    elif changed and version_gate:
        log("✗ live reference tables differ from data/lookups/ — review "
            "data/audit/reference_changes.json, then run scripts/build_reference_seed.py.")
        rc = EX_CHANGED

    log("[5/5] publish · summary-latest.md" + (" + data/lookups/" if update_lookups else ""))
    (config.AUDIT / "summary-latest.md").write_text(text)
    if update_lookups and rc == EX_OK:
        written = seed.update_lookups(frames, checks)
        log(f"      wrote {len(written)} file(s) to {config.LOOKUPS}")
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dwr_reference.pipeline",
                                description="DWR reference tables + boundaries refresh.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = DWR REST + file server (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache")
    p.add_argument("--update-lookups", action="store_true",
                   help="rewrite the committed data/lookups/ tables from this live run")
    p.add_argument("--no-version-gate", dest="version_gate", action="store_false", default=None,
                   help="report changes vs data/lookups/ without exiting 4")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    return run(mode=a.mode, fresh=a.fresh, update_lookups=a.update_lookups,
               version_gate=a.version_gate)


if __name__ == "__main__":
    raise SystemExit(main())
