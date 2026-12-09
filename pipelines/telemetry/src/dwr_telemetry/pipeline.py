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

Hourly (#153): ``--hourly`` retrieves hourly values of every in-scope series in
batches of one water year x one DWR division, newest water year first, and writes
``data/processed/telemetry_hourly/wy<YYYY>.csv`` for each complete water year
(``dwr_telemetry.hourly``). It never clears anything (its raw tree and manifest
survive a daily ``--fresh`` run too) and resumes from the first missing page.
``--water-years`` / ``--division`` narrow it; ``--plan`` only writes the batch table
(``data/audit/hourly-plan.csv``), offline.

Exit codes
----------
0 ok · 1 a required table is missing or failed to validate (hourly: a planned request
or water year is not finished for another reason) · 2 personal-information check
failed · 3 retrieval produced no raw files · 5 the CDSS daily limit was hit (outputs
incomplete; rerun tomorrow or with ``CDSS_API_KEY``; the hourly summary names the
resume command and the request it stopped at).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from dwr_telemetry import audit, clean, config, fetch, hourly, schema, seed, sources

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


def _keep() -> tuple[Path, ...]:
    """What a daily ``--fresh`` run leaves alone: the hourly raw tree and its output
    (weeks of resumable retrieval, #153)."""
    return (config.HOURLY_DIR, config.PROCESSED / hourly.TABLE)


def _clear(directory: Path, keep: tuple[Path, ...] = ()) -> None:
    """Empty a data directory but keep its tracked ``.gitkeep`` and ``keep``."""
    if not directory.exists():
        return
    for child in directory.iterdir():
        if child.name == ".gitkeep" or child in keep:
            continue
        if child.is_dir() and any(k.is_relative_to(child) for k in keep):
            _clear(child, keep)
        elif child.is_dir():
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
        _clear(config.ORIGINAL, _keep())
        _clear(config.PROCESSED, _keep())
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


HOURLY_DEMO = "hourly.json"   # real response: two division-1 stations, 09/30-10/01/2026


def _seed_demo_hourly() -> list[sources.Request]:
    """Offline: one planned hourly request answered by the fixture."""
    cfg = config.load_sources_config()
    req = sources._request(cfg, "hourly", "hourly-wy2026-div1-001", {
        "abbrev": "0100569A,PLAKERCO", "parameter": "DISCHRG,GAGE_HT",
        "startDate": "09/30/2026", "endDate": "10/01/2026"})
    req.meta = {"batch": "wy2026-div1", "water_year": 2026, "division": "1",
                "start": "2026-09-30", "end_exclusive": "2026-10-01", "stations": 2,
                "series": 2, "est_rows": 48}
    req.local_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / HOURLY_DEMO, req.local_path)
    manifest = fetch.read_manifest(config.HOURLY_MANIFEST)
    rows = len(json.loads(req.local_path.read_text())["ResultList"])
    fetch.record(manifest, req, 1, req.local_path, rows, req.url, "fixture", pages=1)
    fetch.write_manifest(manifest, config.HOURLY_MANIFEST)
    return [req]


def run_hourly(*, mode: str = "live", water_years: list[int] | None = None,
               divisions: set[str] | None = None, plan_only: bool = False, log=print) -> int:
    """Hourly values (#153); see the module docstring. Returns an exit code."""
    resume = hourly.resume_command(water_years, divisions)
    today = _dt.datetime.now(_dt.UTC).date()
    log(f"[1/3] plan · hourly · water years {water_years or 'all complete'} · "
        f"divisions {','.join(sorted(divisions)) if divisions else 'all'}")
    if mode == "demo":
        reqs = _seed_demo_hourly()
    else:
        reqs = hourly.plan(seed.in_scope(), today, water_years=water_years, divisions=divisions)
    table = hourly.write_plan(reqs)
    log(f"      {len(reqs):,} request(s) in {len(table):,} batch(es); about "
        f"{int(table['est_rows'].sum()):,} rows, {int(table['est_calls'].sum()):,} calls, "
        f"{table['cum_keyed_days'].iloc[-1] if len(table) else 0} keyed days "
        f"→ {config.AUDIT / hourly.PLAN_CSV_NAME}")
    if plan_only:
        return EX_OK
    info: dict = {"mode": mode, "limit reached": False}
    if mode == "live":
        log(f"[2/3] retrieve · CDSS key {'yes' if config.cdss_api_key() else 'no (anonymous)'}")
        res = fetch.fetch_all(reqs, log=log, manifest_path=config.HOURLY_MANIFEST,
                              record_zero=True)
        info.update({"limit reached": res["limit_reached"], "next request": res["stopped_at"],
                     "fetch errors": len(res["errors"])})
    log("[3/3] publish · complete water years → telemetry_hourly/")
    pub = hourly.publish(log=log)
    reqs_status = hourly.status(hourly.read_requests(), hourly.read_manifest())
    left = reqs_status[~reqs_status["status"].isin(["complete", "zero"])]
    rc = EX_OK
    if info["limit reached"]:
        log(f"✗ the CDSS daily limit was hit at {info['next request']}; resume tomorrow with: "
            f"{resume}")
        rc = EX_LIMIT
    elif len(left) or pub["errors"]:
        log(f"✗ {len(left):,} request(s) unfinished, {len(pub['errors'])} water year(s) failed; "
            f"rerun: {resume}")
        rc = EX_EMPTY
    text = (f"# telemetry hourly — {today}\n\n- **resume command:** `{resume}`\n"
            + hourly.summary(reqs_status, pub, info, resume))
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "summary-latest-hourly.md").write_text(text)
    return rc


def _water_years(text: str) -> list[int]:
    """``2026``, ``2020-2026`` or ``2024,2026`` -> water years, newest first."""
    years: set[int] = set()
    for part in text.split(","):
        lo, _, hi = part.strip().partition("-")
        years.update(range(int(lo), int(hi or lo) + 1))
    return sorted(years, reverse=True)


def _date(text: str) -> _dt.date:
    return _dt.date.fromisoformat(text)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dwr_telemetry.pipeline",
                                description="DWR telemetry: every station parameter, daily.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = DWR REST (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default; the "
                            "hourly tree is kept)")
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
    p.add_argument("--hourly", action="store_true",
                   help="hourly values of every in-scope series, in water-year x division "
                        "batches, resumable (#153; use CDSS_API_KEY)")
    p.add_argument("--water-years", type=_water_years, default=None,
                   help="with --hourly: water years to pull, e.g. 2026 or 2017-2026 "
                        "(default: every complete water year, newest first)")
    p.add_argument("--division", default=None,
                   help="with --hourly: comma-separated DWR water divisions (1-7)")
    p.add_argument("--plan", action="store_true",
                   help="with --hourly: write data/audit/hourly-plan.csv and stop (offline)")
    p.set_defaults(fresh=None)
    a = p.parse_args(argv)
    if a.hourly:
        if a.fresh or a.backfill or a.archive or a.start or a.end:
            p.error("--hourly always resumes and takes no --fresh, --backfill, --archive, "
                    "--start or --end (use --water-years)")
        divisions = {d.strip() for d in a.division.split(",")} if a.division else None
        return run_hourly(mode=a.mode, water_years=a.water_years, divisions=divisions,
                          plan_only=a.plan)
    if a.water_years or a.division or a.plan:
        p.error("--water-years, --division and --plan go with --hourly")
    a.fresh = True if a.fresh is None else a.fresh
    return run(mode=a.mode, fresh=a.fresh, start=a.start, end=a.end, archive=a.archive,
               backfill=a.backfill)


if __name__ == "__main__":
    raise SystemExit(main())
