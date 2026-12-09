"""Hourly values for every in-scope series (#153): plan, status and publication.

The maintainer chose hourly values for all 2,555 in-scope series and no 15-minute raw
values (2026-12-09). The full record is about 330 million rows, far more than DWR's
daily limit allows in one run, so the retrieval is a long sequence of batches, run
day after day and resumed where it stopped.

Batches
-------
One batch is one **water year x one DWR water division**, newest water year first,
divisions 1 to 7 within a year. A batch is one request per **parameter** and at most
``abbrev_batch`` (50) stations, asking from October 1 (or the earliest
``parameterPorStart`` among them) to the next October 1, for the stations where that
parameter is in scope and has started by the end of the water year. One parameter a
request means DWR returns only in-scope rows: asking for the union of a station
batch's parameters (as the daily planner does) would also return the out-of-scope
pairs, 25% more rows against the daily limit for the full record. ``plan_table`` sizes every batch (requests, estimated rows,
estimated calls at ``page_size`` rows a page, cumulative keyed days at
``hourly_rows_per_keyed_day``) and writes ``data/audit/hourly-plan.csv``.

The hourly endpoint includes the midnight of ``endDate``, so a request ends at the
next water year's first hour and ``clean`` drops that hour (it belongs to the next
batch). Complete water years are planned by default; the current, partial water
year only when asked for (``--water-years``), with the end date in its request
names so a later run never reuses its pages.

Resuming
--------
Pages are saved one by one under ``data/original/dwr_rest/hourly/`` with their own
manifest (``HOURLY_MANIFEST``, which also records each request's page count and the
requests DWR answered with zero records). A daily ``--fresh`` run leaves this tree
alone. Rerunning the same command skips every saved page, so a run stopped by the
daily limit (exit 5) continues the next day from the first missing page.

Publication
-----------
``data/processed/telemetry_hourly/wy<YYYY>.csv``, one file per complete water year,
written once every request of that year is complete (and rewritten only when a page
of it is newer than the file). Columns are those of ``telemetry_daily``, with
``measDate`` to the hour (``YYYY-MM-DD HH:MM``, as DWR publishes it). The recent
years are about 1.5 GB each, under Harvard Dataverse's 2.5 GiB per-file limit; a year
that would pass the limit is written as one file per division (``wy<YYYY>-div<D>.csv``).
"""
from __future__ import annotations

import datetime as _dt
import math
import os
import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
from co_pipeline_core import provenance

from dwr_telemetry import config, fetch, parsers, schema, seed
from dwr_telemetry.sources import Request, _request, water_year

#: Harvard Dataverse's per-file upload limit (2.5 GiB).
DATAVERSE_FILE_LIMIT = 2_684_354_560
TABLE = "telemetry_hourly"
REQUESTS_CSV_NAME = "hourly-requests.csv"
PLAN_CSV_NAME = "hourly-plan.csv"


# ── planning ─────────────────────────────────────────────────────────────────
def _slug(code: str) -> str:
    """A parameter code as a file-name part (``TOT_2&4`` -> ``TOT_2-4``)."""
    return re.sub(r"[^A-Za-z0-9_]", "-", code)


def bounds(wy: int) -> tuple[_dt.date, _dt.date]:
    """A water year's first day and the first day of the next one (exclusive end)."""
    return _dt.date(wy - 1, 10, 1), _dt.date(wy, 10, 1)


def _por(series: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(series["parameterPorStart"].astype("string").str.slice(0, 10),
                          errors="coerce").dt.date


def default_water_years(series: pd.DataFrame, today: _dt.date) -> list[int]:
    """Every complete water year with an in-scope series, newest first."""
    first = _por(series).dropna().min()
    last = water_year(today) - 1
    return list(range(last, water_year(first) - 1, -1)) if first else []


def plan(series: pd.DataFrame, today: _dt.date, *, water_years: Iterable[int] | None = None,
         divisions: Iterable[str] | None = None, cfg: dict | None = None) -> list[Request]:
    """The hourly requests, in retrieval order (see the module docstring).

    ``series`` is the in-scope seed (``abbrev``, ``parameter``, ``division``,
    ``parameterPorStart``). Each request's ``meta`` carries its batch, water year,
    division, window and estimated rows (in-scope series x hours)."""
    cfg = cfg or config.load_sources_config()
    fmt = cfg["endpoints"]["hourly"]["date_format"]
    size = int(cfg["abbrev_batch"])
    s = series.assign(por=_por(series)).dropna(subset=["por"])
    wys = list(water_years) if water_years else default_water_years(s, today)
    divs = sorted(set(divisions) if divisions else set(s["division"]),
                  key=lambda d: (len(d), d))
    reqs: list[Request] = []
    for wy in wys:
        lo, hi = bounds(wy)
        suffix = ""
        if hi > today:                       # the current water year: up to today only
            hi, suffix = today + _dt.timedelta(days=1), f"-to{today:%Y%m%d}"
        if lo >= hi:
            continue
        for div in divs:
            sub = s[(s["division"] == div) & (s["por"] < hi)]
            for param in sorted(set(sub["parameter"])):
                part_all = sub[sub["parameter"] == param]
                stations = sorted(set(part_all["abbrev"]))
                for i in range(0, len(stations), size):
                    batch = stations[i:i + size]
                    part = part_all[part_all["abbrev"].isin(batch)]
                    start = max(lo, part["por"].min())
                    hours = sum((hi - max(lo, p)).days * 24 for p in part["por"])
                    name = f"hourly-wy{wy}{suffix}-div{div}-{_slug(param)}-{i // size + 1:03d}"
                    req = _request(cfg, "hourly", name, {
                        "abbrev": ",".join(batch), "parameter": param,
                        "startDate": start.strftime(fmt), "endDate": hi.strftime(fmt)})
                    req.meta = {"batch": f"wy{wy}{suffix}-div{div}", "water_year": wy,
                                "division": div, "parameter": param,
                                "start": start.isoformat(), "end_exclusive": hi.isoformat(),
                                "stations": len(batch), "series": len(part), "est_rows": hours}
                    reqs.append(req)
    return reqs


def plan_table(reqs: list[Request], cfg: dict | None = None) -> pd.DataFrame:
    """One row per batch, in retrieval order, with its size and the cumulative keyed
    days at ``hourly_rows_per_keyed_day``."""
    cfg = cfg or config.load_sources_config()
    page = int(cfg["page_size"])
    per_day = int(cfg["hourly_rows_per_keyed_day"])
    rows = [{**r.meta, "requests": 1, "est_calls": max(1, math.ceil(r.meta["est_rows"] / page))}
            for r in reqs]
    if not rows:
        return pd.DataFrame(columns=["order", "batch", "water_year", "division", "requests",
                                     "stations", "series", "est_rows", "est_calls",
                                     "cum_rows", "cum_keyed_days"])
    df = pd.DataFrame(rows)
    stations = defaultdict(set)                  # a station is asked once per parameter
    for r in reqs:
        stations[r.meta["batch"]].update(r.params["abbrev"].split(","))
    out = (df.groupby("batch", sort=False)
             .agg(water_year=("water_year", "first"), division=("division", "first"),
                  requests=("requests", "sum"), series=("series", "sum"),
                  est_rows=("est_rows", "sum"), est_calls=("est_calls", "sum"))
             .reset_index())
    out.insert(5, "stations", [len(stations[b]) for b in out["batch"]])
    out.insert(0, "order", range(1, len(out) + 1))
    out["cum_rows"] = out["est_rows"].cumsum()
    out["cum_keyed_days"] = (out["cum_rows"] / per_day).round(1)
    return out


def write_plan(reqs: list[Request], cfg: dict | None = None) -> pd.DataFrame:
    """Write the request list (read by ``clean``) and the batch table (for people)."""
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"request": r.name, "url": r.url, **r.meta} for r in reqs]).to_csv(
        config.AUDIT / REQUESTS_CSV_NAME, index=False, lineterminator="\n")
    table = plan_table(reqs, cfg)
    table.to_csv(config.AUDIT / PLAN_CSV_NAME, index=False, lineterminator="\n")
    return table


# ── status ───────────────────────────────────────────────────────────────────
def status(requests: pd.DataFrame, manifest: dict) -> pd.DataFrame:
    """Each planned request: ``complete`` (every page saved), ``zero`` (DWR had no
    records), ``partial`` or ``pending``."""
    pages: dict[str, list[dict]] = defaultdict(list)
    zero = set()
    for meta in manifest.values():
        if meta.get("zero"):
            zero.add(meta["request"])
        else:
            pages[meta["request"]].append(meta)

    def one(name: str) -> str:
        if name in zero:
            return "zero"
        got = pages.get(name)
        if not got:
            return "pending"
        want = max(int(m.get("pages") or 1) for m in got)
        return "complete" if len({m["page"] for m in got}) >= want else "partial"

    return requests.assign(status=[one(n) for n in requests["request"]])


def read_requests() -> pd.DataFrame:
    path = config.AUDIT / REQUESTS_CSV_NAME
    if not path.exists():
        return pd.DataFrame(columns=["request", "url", "batch", "water_year", "division",
                                     "start", "end_exclusive", "est_rows"])
    return pd.read_csv(path, dtype={"division": str})


# ── publication ──────────────────────────────────────────────────────────────
def _window(url: str) -> tuple[str, str]:
    q = parse_qs(urlparse(url).query)

    def iso(text: str) -> str:                       # MM/DD/YYYY -> YYYY-MM-DD 00:00
        month, day, year = text.split("/")
        return f"{year}-{month}-{day} 00:00"

    return iso(q["startDate"][0]), iso(q["endDate"][0])


def request_frame(pages: list[tuple[str, dict]], in_scope: pd.DataFrame) -> pd.DataFrame:
    """One request's pages -> validated hourly rows: in-scope pairs only, inside the
    request's window (the closing midnight belongs to the next request)."""
    frames = [parsers.parse_page(config.ORIGINAL / rel, meta["fields"]) for rel, meta in pages]
    df = pd.concat(frames, ignore_index=True)
    df["parameter"] = seed.normalize_parameter(df["parameter"])
    df["measDate"] = df["measDate"].astype("string").str.slice(0, 16).str.replace("T", " ")
    lo, hi = _window(pages[0][1]["url"])
    keep = set(zip(in_scope["abbrev"], in_scope["parameter"]))
    pairs = pd.Series([p in keep for p in zip(df["abbrev"], df["parameter"])], index=df.index,
                      dtype=bool)
    df = df[pairs & (df["measDate"] >= lo) & (df["measDate"] < hi)]
    return schema.validate(TABLE, df)


def _write(frames_by_div: dict[str, list[Path]], wy: int, out_dir: Path) -> list[Path]:
    """Join a water year's per-request parts into ``wy<YYYY>.csv``, or one file per
    division when the year would pass the Dataverse per-file limit."""
    parts = [p for div in sorted(frames_by_div, key=lambda d: (len(d), d))
             for p in frames_by_div[div]]
    header = ",".join(schema.TABLES[TABLE]["columns"]) + "\n"
    body = sum(p.stat().st_size for p in parts)
    groups = ({f"wy{wy}": parts} if body + len(header) <= DATAVERSE_FILE_LIMIT else
              {f"wy{wy}-div{d}": frames_by_div[d] for d in frames_by_div})
    for old in out_dir.glob(f"wy{wy}*.csv"):
        old.unlink()
    written = []
    for stem, files in groups.items():
        out = out_dir / f"{stem}.csv"
        tmp = out.with_suffix(".csv.part")
        with open(tmp, "w", newline="") as fh:
            fh.write(header)
            for p in files:
                with open(p) as src:
                    fh.write(src.read())
        os.replace(tmp, out)
        written.append(out)
    return written


def publish(*, log=print) -> dict:
    """Write every complete water year that is missing or older than its pages.

    Returns ``{"years": [...], "pending": DataFrame of unfinished requests,
    "files": [(path, bytes, rows)], "errors": [...]}``."""
    manifest = read_manifest()
    reqs = status(read_requests(), manifest)
    in_scope = seed.in_scope()
    out_dir = config.PROCESSED / TABLE
    out_dir.mkdir(parents=True, exist_ok=True)
    pages: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for rel, meta in sorted(manifest.items()):
        if not meta.get("zero"):
            pages[meta["request"]].append((rel, meta))
    result = {"years": [], "pending": reqs[~reqs["status"].isin(["complete", "zero"])],
              "files": [], "errors": []}
    prov: list[provenance.ProvenanceRecord] = []
    for wy, group in reqs.groupby("water_year", sort=False):
        if not group["status"].isin(["complete", "zero"]).all():
            continue
        done = group[group["status"] == "complete"]
        newest = max((config.ORIGINAL / rel).stat().st_mtime
                     for n in done["request"] for rel, _ in pages[n]) if len(done) else 0
        existing = sorted(out_dir.glob(f"wy{wy}*.csv"))
        for n in done["request"]:
            for rel, meta in pages[n]:
                prov.append(provenance.ProvenanceRecord(
                    source=f"hourly/{n}", vintage=f"page {meta['page']}", source_url=meta["url"],
                    retrieved_at=meta["retrieved_at"], sha256=meta["sha256"],
                    extraction_quality="clean", extraction_notes="",
                    parser_module="dwr_telemetry.hourly", source_license=meta.get("license", "")))
        if existing and min(p.stat().st_mtime for p in existing) >= newest:
            result["years"].append(int(wy))
            result["files"] += [(p, p.stat().st_size, None) for p in existing]
            continue
        tmp_dir = out_dir / f".wy{wy}.parts"
        tmp_dir.mkdir(exist_ok=True)
        by_div: dict[str, list[Path]] = defaultdict(list)
        rows = 0
        try:
            for _, r in done.iterrows():
                df = request_frame(pages[r["request"]], in_scope)
                part = tmp_dir / f"{r['request']}.csv"
                df.to_csv(part, index=False, header=False, lineterminator="\n")
                by_div[str(r["division"])].append(part)
                rows += len(df)
            written = _write(by_div, int(wy), out_dir)
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            result["errors"].append({"water_year": int(wy), "error": f"{type(err).__name__}: {err}"})
            log(f"  ✗ hourly wy{wy}: {type(err).__name__}: {err}")
            continue
        finally:
            for p in tmp_dir.glob("*"):
                p.unlink()
            tmp_dir.rmdir()
        result["years"].append(int(wy))
        result["files"] += [(p, p.stat().st_size, rows if len(written) == 1 else None)
                            for p in written]
        log(f"      wy{wy}: {rows:,} hourly rows → {', '.join(p.name for p in written)}")
    provenance.write(prov, out_dir / "provenance.csv")
    return result


def read_manifest() -> dict:
    """The hourly tree's own manifest (a daily ``--fresh`` run keeps it)."""
    return fetch.read_manifest(config.HOURLY_MANIFEST)


def summary(reqs: pd.DataFrame, pub: dict, fetch_info: dict, resume: str) -> str:
    """The hourly section of ``summary-latest.md``."""
    st = reqs["status"].value_counts() if len(reqs) else pd.Series(dtype=int)
    left = reqs[~reqs["status"].isin(["complete", "zero"])] if len(reqs) else reqs
    per_day = int(config.load_sources_config()["hourly_rows_per_keyed_day"])
    todo = int(left["est_rows"].sum()) if len(left) else 0
    counts = (f"- planned requests: {len(reqs):,} · complete {int(st.get('complete', 0)):,} · "
              f"zero records {int(st.get('zero', 0)):,} · partial {int(st.get('partial', 0)):,} · "
              f"pending {int(st.get('pending', 0)):,}")
    years = ", ".join(map(str, sorted(pub["years"]))) or "none yet"
    L = ["", "## Hourly values (#153)", "", counts,
         f"- rows still to fetch (estimated): {todo:,} (about {todo / per_day:.1f} keyed days)",
         f"- water years published: {years}"]
    if fetch_info.get("limit reached"):
        stop = (f"The run exits 5. Resume tomorrow with `{resume}`; it skips every saved page "
                f"and starts at `{fetch_info.get('next request', '?')}`.")
        L += ["", "### ⚠️ Stopped at the CDSS daily limit", "", stop]
    elif len(left):
        L += ["", f"Not finished: rerun `{resume}` to continue (next: `{left['request'].iloc[0]}`)."]
    if pub["files"]:
        L += ["", "| file | bytes | rows | under the 2.5 GiB limit |", "|---|--:|--:|---|"]
        L += [f"| `{p.name}` | {b:,} | {'' if n is None else f'{n:,}'} | "
              f"{'yes' if b <= DATAVERSE_FILE_LIMIT else 'NO'} |" for p, b, n in pub["files"]]
    for e in pub["errors"]:
        L.append(f"- ✗ wy{e['water_year']}: {e['error']}")
    return "\n".join(L) + "\n"


def resume_command(water_years: Iterable[int] | None, divisions: Iterable[str] | None) -> str:
    cmd = "uv run python -m dwr_telemetry.pipeline --mode live --hourly --no-fresh"
    if water_years:
        cmd += " --water-years " + ",".join(map(str, water_years))
    if divisions:
        cmd += " --division " + ",".join(sorted(divisions))
    return cmd
