"""NRCS's published 1991-2020 daily SWE medians, fetched from AWDB (issue #223).

Basin percent of normal divides current SWE by each station's **NRCS median** for
the day. The pipeline does not recompute medians from its own record: NRCS
publishes no median for stations with short or unusable records, and a recomputed
one moved some basin figures by up to 16 points (#223). Using the medians NRCS
serves makes the snapshots match NRCS's own basin reports.

**How AWDB serves them.** The ``data`` endpoint with ``centralTendencyType=MEDIAN``
attaches a ``median`` to each daily value. There is no separate medians endpoint,
and no parameter for the normals period: AWDB serves NRCS's current official
normals (1991-2020). Two consequences:

- A median comes only with a value. A station that did not report on a day gets no
  median for that day. So one request covers the whole current-value window
  (``window_days`` up to the as-of date), and each station's current value is
  paired with the median for **the same date**.
- A station NRCS publishes no median for has values with no ``median`` key. Such
  stations are left out of the basin sums and listed as ``"no NRCS median"``.

**One request per refresh.** All SNOTEL stations go in one comma-separated
``stationTriplets`` list. The request goes through the pipeline's cached, polite
fetch layer (``fetch.fetch_artifact``), the raw response is saved under
``data/original/nrcs_median/current/`` and added to the sha256 manifest, and a
provenance row (``source = nrcs_median``) is added to ``provenance.csv``.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from co_pipeline_core import fetch as _corefetch

from snowpack import config, provenance
from snowpack import fetch as _fetch
from snowpack.sources import Artifact

SOURCE = "nrcs_median"
LICENSE = "Public domain (U.S. federal — USDA NRCS)"
COLUMNS = ["site_id", "date", "median_swe_in"]
WINDOW_DAYS = 7  # must match audit.station_percent_normal's default window


class MediansUnavailable(RuntimeError):
    """No saved NRCS median response covers the as-of date (fetch it first)."""


def _cfg() -> dict:
    return config.load_sources_config()[SOURCE]


def _day(d) -> pd.Timestamp:
    return pd.Timestamp(d).normalize()


def raw_path(target_date) -> Path:
    """Where the median response for an as-of date is saved."""
    return config.ORIGINAL / SOURCE / "current" / f"WTEQ_median_{_day(target_date):%Y-%m-%d}.json"


def artifact(target_date, triplets, window_days: int = WINDOW_DAYS) -> Artifact:
    """The one request for all ``triplets``: daily WTEQ with medians, for the
    ``window_days`` up to and including ``target_date``."""
    cfg = _cfg()
    end = _day(target_date)
    begin = end - pd.Timedelta(days=window_days - 1)
    q = {
        "stationTriplets": ",".join(sorted(set(triplets))),   # sorted: a stable cache key
        "elements": cfg["element"],                            # WTEQ
        "duration": cfg["duration"],                           # DAILY
        "beginDate": f"{begin:%Y-%m-%d}",
        "endDate": f"{end:%Y-%m-%d}",
        "centralTendencyType": cfg["central_tendency_type"],   # MEDIAN
        "returnFlags": "true",
    }
    url = f"{cfg['base_url'].rstrip('/')}/{cfg['data_endpoint']}?{urlencode(q, safe=':,')}"
    return Artifact(SOURCE, "current", url, raw_path(end),
                    {"target_date": f"{end:%Y-%m-%d}", "begin_date": f"{begin:%Y-%m-%d}",
                     "stations": len(set(triplets))})


def _merge_manifest(path: Path) -> None:
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    manifest[str(path.relative_to(config.ORIGINAL))] = provenance.sha256_file(path)
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def record_provenance(art: Artifact, provenance_csv: Path | None = None) -> None:
    """Add (or replace) the ``nrcs_median`` row in ``provenance.csv``. The medians
    feed the basin % of normal and the snapshots, not ``snowpack.csv``."""
    provenance_csv = Path(provenance_csv or config.PROVENANCE_CSV)
    meds = parse(art.local_path)
    rec = provenance.ProvenanceRecord(
        source=SOURCE, vintage="current", source_url=art.url,
        retrieved_at=_dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        sha256=provenance.sha256_file(art.local_path), extraction_quality="clean",
        extraction_notes=(f"NRCS 1991-2020 daily WTEQ medians, {art.metadata['begin_date']} to "
                          f"{art.metadata['target_date']}; {art.metadata['stations']} stations "
                          f"requested, {meds['site_id'].nunique()} with a median. Used for basin "
                          "% of normal and the snapshots; not rows of snowpack.csv."),
        parser_module="snowpack.medians", source_license=LICENSE)
    row = pd.DataFrame([rec.__dict__], columns=provenance.PROVENANCE_COLUMNS)
    if provenance_csv.exists():
        old = pd.read_csv(provenance_csv, dtype=str)
        row = pd.concat([old[old["source"] != SOURCE], row], ignore_index=True)
    provenance_csv.parent.mkdir(parents=True, exist_ok=True)
    row.to_csv(provenance_csv, index=False)


def fetch(target_date, triplets, *, window_days: int = WINDOW_DAYS, force: bool = False,
          sess=None, retry_pauses=None) -> Path | None:
    """Fetch NRCS's medians for ``triplets`` with ONE AWDB request, save the raw
    response, add it to the manifest and to ``provenance.csv``. Returns the saved
    path (``None`` if AWDB answered 404). A failed request is asked again after each
    of ``retry_pauses``; if it still fails, the error propagates to the caller."""
    triplets = sorted(set(triplets))
    if not triplets:
        return None
    art = artifact(target_date, triplets, window_days)
    sess = sess or _fetch._session()
    if retry_pauses is None:
        retry_pauses = _corefetch.RETRY_PAUSES
    got: list = []

    def attempt(a) -> None:
        got.append(_fetch.fetch_artifact(sess, a, force=force))

    try:
        attempt(art)
    except Exception as err:  # noqa: BLE001  (asked again, then raised)
        left = _corefetch.retry_after_pause([(art, err)], attempt, pauses=retry_pauses)
        if left:
            raise left[0][1]
    path = got[0]
    if path is None:
        return None
    _merge_manifest(path)
    record_provenance(art)
    return path


def parse(path: Path) -> pd.DataFrame:
    """One row per (station, day) that carries an NRCS median (``COLUMNS``).
    Values without a ``median`` key (NRCS publishes none) yield no row."""
    rows = []
    for station in json.loads(Path(path).read_text()):
        for block in station.get("data", []):
            if block.get("stationElement", {}).get("elementCode") != "WTEQ":
                continue
            for v in block.get("values", []):
                if v.get("median") is None or not v.get("date"):
                    continue
                rows.append({"site_id": station["stationTriplet"],
                             "date": _day(v["date"][:10]), "median_swe_in": float(v["median"])})
    return pd.DataFrame(rows, columns=COLUMNS)


def load(target_date) -> pd.DataFrame:
    """Parse the saved median response for ``target_date``. Raises
    ``MediansUnavailable`` if it was never fetched."""
    path = raw_path(target_date)
    if not path.exists():
        raise MediansUnavailable(
            f"no NRCS median response for {_day(target_date):%Y-%m-%d} at {path}; "
            "run medians.fetch(...) first (the pipeline does this on a live run)")
    return parse(path)
