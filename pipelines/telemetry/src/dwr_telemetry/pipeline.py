"""Headless pipeline entrypoint — ``python -m dwr_telemetry.pipeline``.

Stages
------
1. retrieve   live: the series inventory (1 call), then daily values of every in-scope
              series in the committed seed (stations batched 50 a request) for the
              window; with ``--archive``, also the one-time snapshots of field discharge
              measurements, rating tables and shift curves | demo: offline fixtures
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → one CSV per table + provenance
4. audit      personal information (gating) · seed drift · coverage · flags
5. publish    ``summary-latest.md``

Window: ``--start`` / ``--end`` (YYYY-MM-DD), else with ``CDSS_API_KEY`` from the start
of the previous water year to today, else the last ``anonymous_days`` days.
``--backfill`` (#153; needs the key): each series' full period of record, in windows
of ``backfill_years`` water years (``sources.plan_backfill``); ``--start`` is then a
floor and ``--end`` the last day. Resumable with ``--no-fresh``.

Exit codes
----------
0 ok · 1 a required table is missing or failed to validate · 2 personal-information
check failed · 3 retrieval produced no raw files · 5 the CDSS daily limit was hit
(outputs incomplete; rerun tomorrow or with ``CDSS_API_KEY``).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from dwr_telemetry import audit, clean, config, fetch, schema, seed, sources

EX_OK, EX_EMPTY, EX_PRIVACY, EX_NO_RAW, EX_LIMIT = 0, 1, 2, 3, 5

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"
#: fixture file -> endpoint. Trimmed real responses (2026-12-09).
DEMO_FIXTURES = {
    "datatypes.json": "datatypes",
    "daily.json": "daily",
    "dischargemeasurements.json": "dischargemeasurements",
    "ratingtables.json": "ratingtables",
    "shiftcurves.json": "shiftcurves",
}


def _seed_demo() -> None:
    cfg = config.load_sources_config()
    manifest = {}
    for name, endpoint in DEMO_FIXTURES.items():
        req = sources.Request(endpoint=endpoint, name="demo", url=f"fixture:tests/fixtures/{name}",
                              fields=sources.endpoint_fields(cfg, endpoint), license=cfg["license"])
        req.local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, req.local_path)
        rows = len(json.loads(req.local_path.read_text())["ResultList"])
        fetch.record(manifest, req, 1, req.local_path, rows, req.url, "fixture")
    fetch.write_manifest(manifest)


def _raw_files() -> list[Path]:
    return [p for p in config.REST_DIR.rglob("*.json") if p.is_file()] if config.REST_DIR.exists() else []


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


def window(start: _dt.date | None, end: _dt.date | None, *, keyed: bool,
           today: _dt.date | None = None) -> tuple[_dt.date, _dt.date]:
    today = today or _dt.datetime.now(_dt.UTC).date()
    d_start, d_end = sources.default_window(
        today, keyed=keyed, anonymous_days=int(config.load_sources_config()["anonymous_days"]))
    return start or d_start, end or d_end


def retrieve_live(*, start=None, end=None, archive: bool = False, backfill: bool = False,
                  log=print) -> dict:
    keyed = bool(config.cdss_api_key())
    scoped = seed.in_scope()
    if backfill:
        last = end or _dt.datetime.now(_dt.UTC).date()
        daily = sources.plan_backfill(scoped, last, since=start)
        window_text = (f"full period of record{f' from {start}' if start else ''} to {last} "
                       f"({len(daily):,} daily requests)")
    else:
        first, last = window(start, end, keyed=keyed)
        daily = sources.plan_daily(scoped, first, last)
        window_text = f"{first} to {last}"
    info = {"CDSS key": "yes" if keyed else "no (anonymous limits)",
            "window": window_text,
            "in-scope series": f"{len(scoped):,} at {scoped['abbrev'].nunique():,} stations"}
    reqs = [sources.plan_inventory()] + daily
    if archive:
        reqs += sources.plan_archive()
        info["archive"] = "discharge measurements, rating tables, shift curves"
    res = fetch.fetch_all(reqs, log=log)
    info["limit reached"] = res["limit_reached"]
    info["fetch errors"] = len(res["errors"])
    info["zero-record batches"] = len(res["zero"])
    return info


def run(*, mode: str = "live", fresh: bool = True, start=None, end=None, archive: bool = False,
        backfill: bool = False, log=print) -> int:
    """Run all stages; return a process exit code (see the module docstring)."""
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} archive={archive} backfill={backfill}")
    if fresh:
        _clear(config.ORIGINAL)
        _clear(config.PROCESSED)
        (config.AUDIT / "fetch_log.json").unlink(missing_ok=True)
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        info = retrieve_live(start=start, end=end, archive=archive, backfill=backfill, log=log)
    else:
        _seed_demo()
        info = {"mode": "demo (offline fixtures)", "limit reached": False}
    n_raw = len(_raw_files())
    log(f"      {n_raw} raw file(s) under {config.ORIGINAL}")
    if n_raw == 0:
        log("✗ retrieval produced no raw files; aborting before clean.")
        return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log("[3/5] clean · one CSV per table")
    frames = clean.run()
    missing = [t for t in schema.REQUIRED if t not in frames]
    log(f"      {len(frames)} table(s) → {config.PROCESSED}"
        + (f"; missing/failed: {', '.join(missing)}" if missing else ""))

    log("[4/5] audit · personal information + coverage")
    checks = audit.privacy(frames)
    cover = audit.coverage(frames, full_inventory=(mode == "live"))
    for c in checks:
        if not c["ok"]:
            log(f"      FAIL {c['check']}: {c['examples']}")

    rc = EX_OK
    if info.get("limit reached"):
        log("✗ the CDSS daily limit was hit: outputs are incomplete (see data/audit/fetch_log.json).")
        rc = EX_LIMIT
    elif missing:
        rc = EX_EMPTY
    if not all(c["ok"] for c in checks):
        rc = EX_PRIVACY

    log("[5/5] publish · summary-latest.md")
    text = audit.summary(frames, checks, cover, info)
    (config.AUDIT / "summary-latest.md").write_text(text)
    return rc


def _date(text: str) -> _dt.date:
    return _dt.date.fromisoformat(text)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dwr_telemetry.pipeline",
                                description="DWR telemetry: every station parameter, daily.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = DWR REST (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache")
    p.add_argument("--start", type=_date, help="first day (YYYY-MM-DD)")
    p.add_argument("--end", type=_date, help="last day (YYYY-MM-DD)")
    p.add_argument("--archive", action="store_true",
                   help="also snapshot discharge measurements, rating tables and shift curves "
                        "(about 575,000 rows; use CDSS_API_KEY)")
    p.add_argument("--backfill", action="store_true",
                   help="every in-scope series' full period of record, in windows of "
                        "backfill_years water years (#153; use CDSS_API_KEY)")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    return run(mode=a.mode, fresh=a.fresh, start=a.start, end=a.end, archive=a.archive,
               backfill=a.backfill)


if __name__ == "__main__":
    raise SystemExit(main())
