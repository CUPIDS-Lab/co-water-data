#!/usr/bin/env python3
"""Cross-check the processed CDSS climate data against NOAA GHCN-Daily (issue #81).

For every station in the processed CSV that has a GHCN-Daily id (NOAA and
CoCoRaHS stations; SNOTEL sites via ``USS00`` + legacy code), fetch the station's
GHCN-Daily series from the NCEI Access Data Service (public, no key) for the
window the CSV covers, cache each response under data/original/ghcn/, and run
``audit.reconcile_ghcn``. Writes data/audit/reconcile-ghcn.json and a dated
Markdown summary, data/audit/ghcn-crosscheck-<date>.md.

  uv run python scripts/ghcn_crosscheck.py [--start 2016-01-01] [--end 2025-12-31]

Run the pipeline first (``python -m climate_stations.pipeline --mode live``).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time

import pandas as pd
import requests

from climate_stations import audit, config, ghcn

UA = "co-water-data/1.0 (research data pipeline; https://github.com/CUPIDS-Lab/co-water-data)"
CACHE = config.ORIGINAL / "ghcn"


def fetch(station: str, start: str, end: str, session: requests.Session) -> list[dict]:
    path = CACHE / f"{station}_{start}_{end}.json"
    if path.exists():  # immutable raw cache: reuse, never rewrite
        return json.loads(path.read_text())
    for attempt in range(4):
        r = session.get(ghcn.daily_url(station, start, end), timeout=180)
        if r.status_code == 200:
            break
        time.sleep(5 * (attempt + 1))
    r.raise_for_status()
    payload = r.json()
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return payload


def _today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def summary_md(res: pd.DataFrame, start: str, end: str) -> str:
    today = _today()
    lines = [f"# GHCN-Daily cross-check — {today}", "",
             (f"CDSS climate series vs. the same station's NOAA GHCN-Daily series, {start} to {end}. "
              "Agreement = same value within 0.005 in (0.5 degF for temperatures). "
              "A fidelity check of the CDSS copy, not an independent measurement."), ""]
    if res.empty:
        return "\n".join(lines + ["No station with a GHCN-Daily id had overlapping data."]) + "\n"
    by = (res.assign(agree=res["agree_rate"] * res["shared_days"])
             .groupby(["network", "variable"])
             .agg(series=("site_id", "size"), shared_days=("shared_days", "sum"), agree=("agree", "sum"))
             .reset_index())
    by["agree_rate"] = (by["agree"] / by["shared_days"]).round(4)
    lines += ["| network | variable | series | shared days | agree |", "|---|---|--:|--:|--:|"]
    for _, r in by.iterrows():
        lines.append(f"| {r['network']} | {r['variable']} | {r['series']} | {int(r['shared_days']):,} "
                     f"| {r['agree_rate']:.2%} |")
    lines += ["", "Per series:", "",
              ("| site_id | network | GHCN id | variable | shared days | agree | agree, CDSS date − 1 | "
               "flag rows | flags agree |"), "|---|---|---|---|--:|--:|--:|--:|--:|"]
    for _, r in res.sort_values(["network", "site_id", "variable"]).iterrows():
        fa = f"{r['flag_agree_rate']:.2%}" if pd.notna(r["flag_agree_rate"]) else "—"
        sh = f"{r['agree_rate_cdss_minus_1d']:.2%}" if pd.notna(r["agree_rate_cdss_minus_1d"]) else "—"
        lines.append(f"| {r['site_id']} | {r['network']} | {r['ghcn_id']} | {r['variable']} | "
                     f"{r['shared_days']:,} | {r['agree_rate']:.2%} | {sh} | {r['flag_rows']:,} | {fa} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--start", default="2016-01-01", help="earliest date to compare (ISO)")
    ap.add_argument("--end", default=None, help="latest date to compare (ISO; default: CSV max)")
    args = ap.parse_args()

    df = pd.read_csv(config.CANONICAL_CSV, dtype={"site_id": str}, usecols=["site_id", "datetime"])
    df["datetime"] = pd.to_datetime(df["datetime"])
    seed = pd.read_csv(config.STATIONS_CSV, dtype=str)
    session = requests.Session()
    session.headers["User-Agent"] = UA

    frames = []
    for _, st in seed[seed["site_id"].isin(df["site_id"].unique())].iterrows():
        gid = ghcn.ghcn_id(st["network"], st["site_id_network"])
        if not gid:
            continue
        span = df[df["site_id"] == st["site_id"]]["datetime"]
        start = max(span.min(), pd.Timestamp(args.start)).date().isoformat()
        end = min(span.max(), pd.Timestamp(args.end)).date().isoformat() if args.end \
            else span.max().date().isoformat()
        if start > end:
            continue
        payload = fetch(gid, start, end, session)
        frames.append(ghcn.parse(payload, st["site_id"]))
        print(f"  {st['site_id']:>6} {st['network']:<8} {gid}  {start}..{end}  {len(payload):,} days")
    g = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=ghcn.COLUMNS)
    res = audit.reconcile_ghcn(g)
    end = args.end or df["datetime"].max().date().isoformat()
    out = config.AUDIT / f"ghcn-crosscheck-{_today()}.md"
    out.write_text(summary_md(res, args.start, end))
    print(f"wrote {out} ({len(res)} series)")


if __name__ == "__main__":
    main()
