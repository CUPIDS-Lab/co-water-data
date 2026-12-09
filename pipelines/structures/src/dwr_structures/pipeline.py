"""Headless pipeline entrypoint — ``python -m dwr_structures.pipeline``.

Stages
------
1. retrieve   live: the structures master list (by division, or ``--water-districts``),
              then water classes + annual + monthly diversion records for the WDIDs in
              scope (default: the committed conveyance seed; ``--scope active``: every
              ``ciuCode A`` structure in the structures pulled), optional daily records
              (``--daily``), and telemetry discharge for the cross-check | demo: the
              offline fixtures
2. audit-raw  ``audit.profile_raw``
3. clean      ``clean.run`` → one CSV per table + provenance
4. audit      personal-information checks (gating) · coverage · telemetry cross-check
5. publish    ``summary-latest.md``

Without a CDSS key (anonymous: 1,000 calls and 600,000 rows a day) the monthly records
are limited to the last ``anonymous.monthly_water_years`` water years, the cross-check
is skipped, and ``--daily`` is refused.

Exit codes
----------
0 ok · 1 a required table is missing or failed to validate · 2 personal-information
check failed · 3 retrieval produced no raw files · 5 the CDSS daily limit was hit
(outputs are incomplete; rerun tomorrow or with ``CDSS_API_KEY``).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from dwr_structures import audit, clean, config, crosscheck, fetch, schema, seed, sources

EX_OK, EX_EMPTY, EX_PRIVACY, EX_NO_RAW, EX_LIMIT = 0, 1, 2, 3, 5

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"
#: fixture file -> (endpoint, request name). Trimmed real responses (2026-12-09) for
#: the Adams, Moffat and Roberts tunnels plus a slice of water district 4.
DEMO_FIXTURES = {
    "structures.json": ("structures", "demo"),
    "waterclasses.json": ("waterclasses", "demo"),
    "divrecyear.json": ("divrecyear", "demo"),
    "divrecmonth.json": ("divrecmonth", "demo"),
    "divrecday.json": ("divrecday", "demo"),
    "telemetryday.json": ("telemetryday", "demo"),
}


def _seed_demo() -> None:
    cfg = config.load_sources_config()
    manifest = {}
    for name, (endpoint, req_name) in DEMO_FIXTURES.items():
        req = sources.Request(endpoint=endpoint, name=req_name, url=f"fixture:tests/fixtures/{name}",
                              fields=sources.endpoint_fields(cfg, endpoint), license=cfg["license"])
        req.local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, req.local_path)
        rows = len(json.loads(req.local_path.read_text())["ResultList"])
        fetch.record(manifest, req, 1, req.local_path, rows, req.url, "fixture")
    fetch.write_manifest(manifest)


def _raw_files() -> list[Path]:
    if not config.REST_DIR.exists():
        return []
    return [p for p in config.REST_DIR.rglob("*.json") if p.is_file()]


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


def scope_wdids(scope: str, *, divisions=None, water_districts=None) -> list[str]:
    """The WDIDs whose water classes and records are pulled."""
    if scope == "active":
        st = clean.run(write=False).get("structures")
        if st is None:
            return []
        return sorted(st.loc[st["ciuCode"] == "A", "wdid"].dropna())
    conv = seed.load_conveyances()
    if water_districts:
        conv = conv[conv["waterDistrict"].isin({str(d) for d in water_districts})]
    elif divisions:
        conv = conv[conv["division"].isin({str(d) for d in divisions})]
    return sorted(set(conv["wdid"].dropna()))


def retrieve_live(*, scope: str, divisions=None, water_districts=None, daily: bool = False,
                  crosscheck_wy: int | None = None, log=print) -> dict:
    cfg = config.load_sources_config()
    keyed = bool(config.cdss_api_key())
    info: dict = {"CDSS key": "yes" if keyed else "no (anonymous limits)", "scope": scope}
    if daily and not keyed:
        raise SystemExit("--daily needs CDSS_API_KEY (daily records are ~42k rows per large ditch)")

    log("      structures master list")
    res = [fetch.fetch_all(sources.plan_structures(cfg, divisions=divisions,
                                                   water_districts=water_districts), log=log)]
    wdids = scope_wdids(scope, divisions=divisions, water_districts=water_districts)
    info["WDIDs in scope"] = len(wdids)

    today = _dt.datetime.now(_dt.UTC).date()
    last_wy = sources.last_complete_water_year(today)
    month_start = None
    if not keyed:
        n = int(cfg["anonymous"]["monthly_water_years"])
        month_start = sources.water_year_bounds(last_wy - n + 1)[0]
    info["monthly window"] = f"from {month_start}" if month_start else "full period of record"
    reqs = (sources.plan_by_wdid("waterclasses", wdids, cfg)
            + sources.plan_by_wdid("divrecyear", wdids, cfg)
            + sources.plan_by_wdid("divrecmonth", wdids, cfg, start=month_start))
    if daily:
        reqs += sources.plan_by_wdid("divrecday", wdids, cfg)
    if keyed:
        # diversion records lag the water year by about a year (commissioners publish
        # after the irrigation season), so the default compares the year before last
        wy = crosscheck_wy or last_wy - 1
        conv = seed.load_conveyances()
        abbrevs = sorted(set(conv.loc[conv["wdid"].isin(wdids), "abbrev"].dropna()))
        start, end = sources.water_year_bounds(wy)
        reqs += sources.plan_telemetry(abbrevs, start, end, cfg)
        info["cross-check"] = f"water year {wy}, {len(abbrevs)} station(s)"
    else:
        info["cross-check"] = "skipped (no CDSS key)"
    log("      water classes + diversion records")
    res.append(fetch.fetch_all(reqs, log=log))
    info["limit reached"] = any(r["limit_reached"] for r in res)
    info["fetch errors"] = sum(len(r["errors"]) for r in res)
    return info


def run(*, mode: str = "live", fresh: bool = True, scope: str = "conveyances",
        divisions=None, water_districts=None, daily: bool = False,
        crosscheck_wy: int | None = None, log=print) -> int:
    """Run all stages; return a process exit code (see the module docstring)."""
    log(f"[1/5] retrieve · mode={mode} fresh={fresh} scope={scope}")
    if fresh:
        _clear(config.ORIGINAL)
        _clear(config.PROCESSED)
        (config.AUDIT / "fetch_log.json").unlink(missing_ok=True)
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)
    if mode == "live":
        info = retrieve_live(scope=scope, divisions=divisions, water_districts=water_districts,
                             daily=daily, crosscheck_wy=crosscheck_wy, log=log)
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

    log("[4/5] audit · personal information + coverage + cross-check")
    checks = audit.privacy(frames)
    cover = audit.coverage(frames)
    cross = None
    if "diversions_monthly" in frames and "telemetry_discharge_daily" in frames:
        cross = crosscheck.crosscheck(frames["diversions_monthly"],
                                      frames["telemetry_discharge_daily"], seed.load_conveyances())
        cross.to_csv(config.PROCESSED / "conveyance_crosscheck.csv", index=False,
                     lineterminator="\n")
        frames["conveyance_crosscheck"] = cross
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
    text = audit.summary(frames, checks, cover, cross, info)
    (config.AUDIT / "summary-latest.md").write_text(text)
    return rc


def _ints(text: str | None) -> list[int] | None:
    return [int(x) for x in text.split(",") if x.strip()] if text else None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dwr_structures.pipeline",
                                description="DWR structures, water classes and diversion records.")
    p.add_argument("--mode", choices=["live", "demo"], default="live",
                   help="live = DWR REST (default); demo = offline fixtures")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original and data/processed first (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="reuse the data/original cache")
    p.add_argument("--scope", choices=["conveyances", "active"], default="conveyances",
                   help="WDIDs whose diversion records are pulled: the committed conveyance "
                        "seed (default) or every active structure pulled")
    p.add_argument("--divisions", help="comma-separated water divisions (default: all 7)")
    p.add_argument("--water-districts", help="comma-separated water districts (overrides --divisions)")
    p.add_argument("--daily", action="store_true", help="also pull daily records (needs CDSS_API_KEY)")
    p.add_argument("--crosscheck-wy", type=int, help="water year for the telemetry cross-check")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    return run(mode=a.mode, fresh=a.fresh, scope=a.scope, divisions=_ints(a.divisions),
               water_districts=_ints(a.water_districts), daily=a.daily,
               crosscheck_wy=a.crosscheck_wy)


if __name__ == "__main__":
    raise SystemExit(main())

