"""Headless entrypoint — ``python -m groundwater.pipeline``.

Modes:

- ``--mode live`` (the monthly CI refresh): every water-level well and
  geophysical-log well (per division), plus the measurements and log picks
  **modified in the last ``recent_days``** (DWR allows ``min-modified`` only within
  two years). About 20 calls; no key needed.
- ``--mode history``: ``live`` plus the **full level history, one request per well**
  (about 23,000) and the picks of every log well (about 6,100). Needs
  ``CDSS_API_KEY``; resumable with ``--no-fresh --vintage <date>``; ``--wells``
  limits it to a sample, ``--network-only`` to the monitoring-network wells.
- ``--mode demo``: offline, from the trimmed real responses in ``tests/fixtures/``.

``live`` and ``history`` also fetch the USGS cross-walk (#155): about 210 batched
USGS Water Data API calls for the site ids the wells carry (``USGS_API_KEY``
optional). ``--levels-base CSV`` merges a previous ``water-levels.csv`` (a history
vintage) under this run's measurements, latest ``modified`` winning, so a monthly
run can publish the full record (docs/reference/decision-log.md, 2026-12-09).

Exit codes: 0 ok · 1 clean produced zero wells · 3 retrieval produced nothing.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from groundwater import audit, clean, config, fetch, sources, usgs

EX_OK, EX_EMPTY, EX_PARTIAL, EX_NO_RAW = 0, 1, 2, 3

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"
#: fixture → (table, saved file name, the request it answered)
DEMO_FILES = {
    "wells_div7_sample.json": ("wells", "div7_p001.json", {"division": 7}),
    "log_wells_div2_sample.json": ("log_wells", "div2_p001.json", {"division": 2}),
    "levels_recent_sample.json": ("levels", "recent_p001.json", {"min-modified": "12/19/2024"}),
    "levels_well1_sample.json": ("levels", "well1_p001.json", {"wellId": 1}),
    "picks_recent_sample.json": ("picks", "recent_p001.json", {"min-modified": "12/19/2024"}),
}


def _clear_original() -> None:
    if not config.ORIGINAL.exists():
        return
    for child in config.ORIGINAL.iterdir():
        if child.name == ".gitkeep":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()


def seed_demo(vintage: str) -> None:
    for fx, (table, name, params) in DEMO_FILES.items():
        dest = config.ORIGINAL / sources.SOURCE_SLUG[table] / vintage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / fx, dest)
        fetch._record_url(dest, sources.url(table, params))


USGS_FIXTURES = {"locations": "usgs_locations_sample.json", "levels": "usgs_levels_sample.json"}


def seed_demo_usgs(vintage: str) -> None:
    """The USGS cross-walk responses for the demo wells (trimmed real responses)."""
    folder = config.ORIGINAL / usgs.SOURCE / vintage
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in usgs.discover(_usgs_ids(vintage)):
        dest = folder / name
        shutil.copyfile(FIXTURES / USGS_FIXTURES[name.split("_b")[0]], dest)
        fetch._record_url(dest, url)


def _usgs_ids(vintage: str) -> list[str]:
    """Distinct USGS site ids carried by the saved water-level wells."""
    folder = config.ORIGINAL / sources.SOURCE_SLUG["wells"] / vintage
    ids = {usgs.normalize_site_id(row.get("usgsSiteId"))
           for path in folder.glob("div*_p*.json")
           for row in json.loads(path.read_text()).get("ResultList", [])}
    return sorted(i for i in ids if i)


def _ids(vintage: str, table: str, *, network_only: bool = False) -> list[int]:
    folder = config.ORIGINAL / sources.SOURCE_SLUG[table] / vintage
    ids = set()
    for path in folder.glob("div*_p*.json"):
        for row in json.loads(path.read_text()).get("ResultList", []):
            if table == "log_wells" and not row.get("aquiferPicks"):
                continue
            if network_only and not row.get("publicationName"):
                continue
            ids.add(int(row["wellId"]))
    return sorted(ids)


def publish(summary: str) -> Path:
    return audit.write_report(summary, "summary-latest.md")


def run(*, mode: str = "demo", fresh: bool = True, vintage: str | None = None,
        wells: list[int] | None = None, network_only: bool = False,
        levels_base: Path | None = None, log=print) -> int:
    vintage = vintage or _dt.datetime.now(_dt.UTC).date().isoformat()
    if fresh:
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)

    log(f"[1/5] retrieve · mode={mode} vintage={vintage}")
    if mode == "demo":
        seed_demo(vintage)
        seed_demo_usgs(vintage)
    else:
        n_errors = len(_fetch_errors())
        # Anchor the monthly windows to the vintage, not to the clock: a resumed
        # `--no-fresh --vintage <date>` run then finds its saved windows instead of
        # requesting a new set under new keys every day (#155).
        windows_to = _dt.date.fromisoformat(vintage)
        saved = fetch.fetch_all(sources.discover(vintage, today=windows_to), log=log)
        saved += fetch.fetch_usgs(vintage, _usgs_ids(vintage), log=log)
        if mode == "history":
            well_ids = wells or _ids(vintage, "wells", network_only=network_only)
            log_ids = [] if wells else _ids(vintage, "log_wells")
            log(f"      history: {len(well_ids):,} wells, {len(log_ids):,} log wells")
            saved += fetch.fetch_all(sources.discover_history(vintage, well_ids, log_ids), log=log)
        if not saved:
            log("✗ retrieval produced no raw files — empty/failed pull; aborting.")
            return EX_NO_RAW

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log("[3/5] clean · person-free columns; non-network wells rounded to 0.01°")
    try:
        tables = clean.run(vintage, fail_on_empty=True, levels_base=levels_base)
    except RuntimeError as err:
        log(f"✗ {err}")
        return EX_EMPTY
    log("      " + " ".join(f"{t}={len(tables[t]):,}"
                            for t in ("wells", "levels", "log_wells", "picks", "usgs_crosswalk")
                            if t in tables))

    log("[4/5] audit · summary")
    summary = audit.summarize(tables)
    audit.write_report(summary, f"summary-{vintage}.md")

    log("[5/5] publish · summary-latest.md")
    publish(summary)
    if mode != "demo" and (failed := len(_fetch_errors()) - n_errors):
        log(f"✗ {failed} request(s) failed (data/audit/fetch_errors.json): the pull is partial")
        return EX_PARTIAL
    return EX_OK


def _fetch_errors() -> list:
    path = config.AUDIT / "fetch_errors.json"
    return json.loads(path.read_text()) if path.exists() else []


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m groundwater.pipeline",
                                description="Colorado groundwater levels and geophysical logs.")
    p.add_argument("--mode", choices=["demo", "live", "history"], default="live",
                   help="live = wells + last two years of changes (default; the monthly CI); "
                        "history = plus every well's full record (needs CDSS_API_KEY); "
                        "demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="keep data/original: resume an interrupted history pull")
    p.add_argument("--vintage", default=None, help="snapshot date YYYY-MM-DD (default today, UTC)")
    p.add_argument("--wells", default=None, help="comma-separated wellIds for a history sample")
    p.add_argument("--network-only", action="store_true",
                   help="history for monitoring-network wells only (publicationName set)")
    p.add_argument("--levels-base", type=Path, default=None,
                   help="a previous water-levels.csv (a history vintage) to merge this run onto")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    wells = [int(w) for w in a.wells.split(",")] if a.wells else None
    return run(mode=a.mode, fresh=a.fresh, vintage=a.vintage, wells=wells,
               network_only=a.network_only, levels_base=a.levels_base)


if __name__ == "__main__":
    raise SystemExit(main())
