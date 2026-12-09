"""Headless entrypoint — ``python -m well_permits.pipeline``.

Three modes, because this dataset is a **dated archive snapshot, not a monthly
refresh** (issue #99):

- ``--mode snapshot`` — the full pull: every well permit, the Ground Water
  Commission final permits and the permit action history (#140), saved under
  ``data/original/<source>/<date>/``, then clean → audit → publish. About 16
  permit calls of up to 50,000 rows plus about 150 action-history calls; anonymous
  DWR access allows 600,000 rows a day, so set ``CDSS_API_KEY`` (or split the pull
  with ``--prefixes``). A maintainer runs this deliberately, then deposits the
  result to Dataverse as a new dated version.
- ``--mode live`` — what the monthly CI refresh runs: a cheap check (seven one-row
  REST calls and one aggregate Socrata query) that refreshes the REST-vs-Socrata
  count reconciliation, so drift since the last snapshot is visible. No permit rows
  are fetched.
- ``--mode demo`` — offline: seeds trimmed real responses from ``tests/fixtures/``
  and runs clean → audit → publish. CI runs this on every PR.

Exit codes: 0 ok · 1 clean produced zero rows · 3 retrieval produced nothing.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
from pathlib import Path

from well_permits import audit, clean, config, fetch

EX_OK, EX_EMPTY, EX_NO_RAW = 0, 1, 3

FIXTURES = config.PROJECT_DIR / "tests" / "fixtures"
DEMO_FILES = {  # fixture → path under data/original/<source>/<vintage>/
    "dwr_wellpermit_receipt0_sample.json": ("dwr_wellpermit", "receipt-0_p001.json"),
    "gwc_final_permits_sample.json": ("gwc_final_permits", "p001.json"),
    "dwr_wellpermit_counts.json": ("counts", "dwr_wellpermit_counts.json"),
    "socrata_wumm_counts.json": ("counts", "socrata_wumm_counts.json"),
    "dwr_permitaction_div6_permit-issued_sample.json":
        ("dwr_permitaction", "div6_permit-issued_18500101-20261210_p001.json"),
}


def _clear_original() -> None:
    """Empty ``data/original/`` but keep the tracked ``.gitkeep``."""
    if not config.ORIGINAL.exists():
        return
    for child in config.ORIGINAL.iterdir():
        if child.name == ".gitkeep":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()


def seed_demo(vintage: str) -> None:
    for fx, (source, name) in DEMO_FILES.items():
        dest = config.ORIGINAL / source / vintage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / fx, dest)


def fetched_rows_per_division(vintage: str) -> dict[int | None, int]:
    """Raw rows received per division in a snapshot (before de-duplication);
    ``None`` counts the rows with no division."""
    out: dict[int | None, int] = {}
    for path in (config.ORIGINAL / "dwr_wellpermit" / vintage).glob("receipt-*_p*.json"):
        for row in json.loads(path.read_text()).get("ResultList", []):
            div = row.get("division")
            div = int(div) if div not in (None, "") else None
            out[div] = out.get(div, 0) + 1
    return out


def reconcile(vintage: str | None, *, with_fetched: bool) -> str:
    counts_dir = (config.ORIGINAL / "counts" / vintage) if vintage else audit.latest_counts_dir()
    if counts_dir is None or not counts_dir.exists():
        return "## Count reconciliation\n\n_No counts retrieved._\n"
    rest, soc = audit.load_counts(counts_dir)
    if not rest or not soc:
        return "## Count reconciliation\n\n_Counts incomplete; see fetch_errors.json._\n"
    fetched = fetched_rows_per_division(vintage) if (with_fetched and vintage) else None
    text = audit.reconcile_markdown(audit.reconcile_counts(rest, soc, fetched))
    audit.write_report(text, "count-reconciliation.md")
    return text


def publish(summary: str) -> Path:
    """Write the stable-named summary the CI job surfaces. The Dataverse deposit is
    a separate, human-confirmed step (``dataverse/DEPOSIT.md``)."""
    return audit.write_report(summary, "summary-latest.md")


def run(*, mode: str = "demo", fresh: bool = True, prefixes: str | None = None,
        sources: list[str] | None = None, vintage: str | None = None,
        divisions: list[int] | None = None, log=print) -> int:
    vintage = vintage or _dt.datetime.now(_dt.UTC).date().isoformat()
    if fresh and mode != "live":
        _clear_original()
    config.ORIGINAL.mkdir(parents=True, exist_ok=True)

    if mode == "live":
        log("[1/2] counts · REST per-division totals + Socrata wumm-7awb group-by")
        res = fetch.fetch_counts(vintage=vintage)
        log(f"      {len(res['errors'])} error(s)")
        text = reconcile(vintage, with_fetched=False)
        if "_No counts" in text or "_Counts incomplete" in text:
            publish("# Well-permits count check\n\n" + text)
            log("✗ count check failed; see data/audit/fetch_errors.json")
            return EX_NO_RAW
        log("[2/2] publish · summary-latest.md (count check only; no permit rows fetched)")
        publish("# Well-permits count check (monthly)\n\n"
                "The archive snapshot itself is refreshed only by `--mode snapshot`.\n\n" + text)
        return EX_OK

    log(f"[1/5] retrieve · mode={mode} vintage={vintage} receipt prefixes={prefixes or 'all'}")
    if mode == "snapshot":
        fetch.fetch_counts(vintage=vintage)
        saved = fetch.fetch_all(vintage, sources_=sources, prefixes=prefixes,
                                divisions=divisions, log=log)
        if not saved:
            log("✗ retrieval produced no raw files — empty/failed pull; aborting.")
            return EX_NO_RAW
    else:
        seed_demo(vintage)

    log("[2/5] audit-raw · profile_raw")
    audit.profile_raw()

    log("[3/5] clean · person-free columns, coordinates rounded to 0.01°")
    try:
        tables = clean.run(vintage, fail_on_empty=True)
    except RuntimeError as err:
        log(f"✗ {err}")
        return EX_EMPTY
    log(f"      permits={len(tables['permits']):,} "
        f"final_permits={len(tables['final_permits']):,} actions={len(tables['actions']):,}")

    log("[4/5] audit · summary + count reconciliation")
    summary = audit.summarize(tables, raw_permit_rows=int(tables["raw_permit_rows"]["n"][0]))
    summary += "\n" + reconcile(vintage, with_fetched=(mode == "snapshot"))
    audit.write_report(summary, f"summary-{vintage}.md")

    log("[5/5] publish · summary-latest.md")
    publish(summary)
    return EX_OK


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m well_permits.pipeline",
                                description="Colorado well permits: dated, person-free snapshot.")
    p.add_argument("--mode", choices=["demo", "live", "snapshot"], default="demo",
                   help="demo = offline fixtures (default); live = monthly count check only; "
                        "snapshot = full dated pull (needs CDSS_API_KEY for one day)")
    fresh = p.add_mutually_exclusive_group()
    fresh.add_argument("--fresh", dest="fresh", action="store_true",
                       help="clear data/original first (default)")
    fresh.add_argument("--no-fresh", dest="fresh", action="store_false",
                       help="keep data/original: resume an interrupted snapshot")
    p.add_argument("--prefixes", default=None,
                   help="receipt first characters to pull, e.g. 0 or 123456789CU, for a "
                        "snapshot split over days (default: 0-9 and A-Z)")
    p.add_argument("--sources", default=None,
                   help="comma-separated: dwr_wellpermit,gwc_final_permits,dwr_permitaction")
    p.add_argument("--divisions", default=None,
                   help="action history only: water divisions to sweep, e.g. 6 or 1,2 "
                        "(default: all seven)")
    p.add_argument("--vintage", default=None,
                   help="snapshot date YYYY-MM-DD (default today); with --no-fresh, resumes "
                        "a snapshot begun on an earlier day")
    p.set_defaults(fresh=True)
    a = p.parse_args(argv)
    sources = [s.strip() for s in a.sources.split(",")] if a.sources else None
    divisions = [int(d) for d in a.divisions.split(",")] if a.divisions else None
    return run(mode=a.mode, fresh=a.fresh, prefixes=a.prefixes, sources=sources,
               vintage=a.vintage, divisions=divisions)


if __name__ == "__main__":
    raise SystemExit(main())
