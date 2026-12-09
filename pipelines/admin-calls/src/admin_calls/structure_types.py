"""The committed WDID → ``structureType`` seed: ``data/lookups/structure_types.csv`` (#157).

DWR's call records have no ``structureType``, so the personal-information rule (#93)
needs DWR's own classification of each calling, priority and bounding structure to
decide which ones are wells. The seed holds one row per WDID that appears in the call
history, with the ``structureType`` DWR's ``structures`` endpoint gives it (the same
endpoint and field the structures pipeline, #97, publishes). Only ``wdid`` and
``structureType`` are requested: no names, owners or coordinates.

The pipeline reads the seed; it never reads another pipeline's processed output at
run time. ``scripts/build_structure_type_seed.py`` regenerates it (one call-history
request plus one ``structures`` request per 50 WDIDs, about 55 on 2026-12-09) and
rewrites ``data/lookups/manifest.csv`` with the source URL, retrieval time, row
count and checksum. Log each regeneration in ``docs/reference/decision-log.md``.

A WDID the seed does not hold (a call placed after the seed was built, or a WDID the
``structures`` endpoint does not return) falls back to the name test
(``schema.WELL_NAME``); ``audit`` counts those WDIDs so a stale seed is visible.
"""
from __future__ import annotations

import datetime as _dt
import json
from collections.abc import Iterable
from functools import lru_cache
from urllib.parse import urlencode

import pandas as pd
from co_pipeline_core.provenance import sha256_file

from admin_calls import config

STRUCTURE_TYPES_CSV = config.LOOKUPS / "structure_types.csv"
SEED_MANIFEST_CSV = config.LOOKUPS / "manifest.csv"

SEED_COLUMNS = ["wdid", "structureType"]
MANIFEST_COLUMNS = ["table", "source_url", "retrieved_at", "wdids_requested", "rows",
                    "csv_sha256"]
#: The ``structures`` request: WDID batches of 50 keep the URL short (a batch of 130
#: drew HTTP 500 in the structures pipeline's survey, #97).
STRUCTURES_ENDPOINT = "structures/"
STRUCTURES_FIELDS = ("wdid", "structureType")
WDID_BATCH = 50

#: The call-table columns that hold a WDID.
WDID_COLUMNS = ("location_wdid", "priority_wdid", "bounding_wdid")


def call_wdids(calls: pd.DataFrame) -> list[str]:
    """Every distinct seven-digit WDID in the calling, priority and bounding columns."""
    vals = pd.concat([calls[c] for c in WDID_COLUMNS if c in calls.columns], ignore_index=True)
    vals = vals.dropna().astype(str).str.strip()
    return sorted(set(vals[vals.str.fullmatch(r"\d{7}")]))


def unseeded_wdids(calls: pd.DataFrame, types: dict[str, str | None] | None = None) -> list[str]:
    """The call WDIDs the seed does not hold (decided by the name test instead)."""
    types = load() if types is None else types
    return [w for w in call_wdids(calls) if w not in types]


def batch_urls(wdids: Iterable[str], *, base_url: str | None = None,
               batch: int = WDID_BATCH) -> list[str]:
    """One ``structures`` URL per batch of WDIDs (``fields=wdid,structureType``; no key)."""
    base = (base_url or config.load_sources_config()["base_url"]).rstrip("/")
    ids = list(wdids)
    urls = []
    for i in range(0, len(ids), batch):
        q = {"format": "json", "fields": ",".join(STRUCTURES_FIELDS),
             "wdid": ",".join(ids[i:i + batch])}
        urls.append(f"{base}/{STRUCTURES_ENDPOINT}?{urlencode(q, safe=',')}")
    return urls


def build_from_records(records: list[dict]) -> pd.DataFrame:
    """``structures`` records → the seed frame (one row per WDID, sorted).

    ``structureType`` is kept as DWR publishes it; a blank type stays blank (the rule
    treats it as a well, ``co_pipeline_core.personal_info.is_well_type``)."""
    df = pd.DataFrame.from_records(records or [], columns=list(STRUCTURES_FIELDS))
    df["wdid"] = df["wdid"].astype("string").str.strip()
    df = df[df["wdid"].str.fullmatch(r"\d{7}", na=False)]
    df["structureType"] = df["structureType"].astype("string").str.strip().replace("", pd.NA)
    df = df.drop_duplicates("wdid").sort_values("wdid").reset_index(drop=True)
    return df[SEED_COLUMNS]


def fetch_structure_types(sess, wdids: list[str]) -> list[dict]:
    """GET every batch (404 = none of the batch found); return the raw records."""
    from admin_calls import fetch

    records: list[dict] = []
    for url in batch_urls(wdids):
        resp = fetch.live_get(sess, url)
        if resp.status_code == 404:
            continue
        resp.raise_for_status()
        records.extend(json.loads(resp.content).get("ResultList") or [])
    return records


def write_seed(seed: pd.DataFrame, *, wdids_requested: int,
               retrieved_at: str | None = None) -> None:
    """Write ``structure_types.csv`` and its provenance row in ``manifest.csv``."""
    config.LOOKUPS.mkdir(parents=True, exist_ok=True)
    seed.to_csv(STRUCTURE_TYPES_CSV, index=False, lineterminator="\n")
    base = config.load_sources_config()["base_url"].rstrip("/")
    url = (f"{base}/{STRUCTURES_ENDPOINT}?format=json&fields={','.join(STRUCTURES_FIELDS)}"
           f"&wdid=<{WDID_BATCH} WDIDs per request>")
    row = {"table": "structure_types", "source_url": url,
           "retrieved_at": retrieved_at or _dt.datetime.now(_dt.UTC).strftime(
               "%Y-%m-%dT%H:%M:%SZ"),
           "wdids_requested": wdids_requested, "rows": len(seed),
           "csv_sha256": sha256_file(STRUCTURE_TYPES_CSV)}
    pd.DataFrame([row], columns=MANIFEST_COLUMNS).to_csv(SEED_MANIFEST_CSV, index=False,
                                                         lineterminator="\n")


@lru_cache(maxsize=1)
def load() -> dict[str, str | None]:
    """The committed seed as ``{wdid: structureType}`` (``None`` for a blank type).
    Empty when the seed file is absent."""
    if not STRUCTURE_TYPES_CSV.exists():
        return {}
    df = pd.read_csv(STRUCTURE_TYPES_CSV, dtype=str, keep_default_na=False)
    return {w: (t or None) for w, t in zip(df["wdid"], df["structureType"], strict=True)}
