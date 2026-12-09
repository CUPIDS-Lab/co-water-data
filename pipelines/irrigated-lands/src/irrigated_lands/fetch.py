"""Downloader: stream each zip to a temporary directory, hash it, extract, delete.

A geodatabase can't select columns before download, and some of these zips also
hold well layers with ``WELL_NAME``. So the zip never lands under ``data/``: it is
streamed to a temporary directory outside the repository (the system temp dir),
hashed, and, for an ``extract`` archive, its irrigated-lands layers are read for
the configured columns only. That person-free extract is the raw file written to
``data/original/parcels/<name>.csv``; the zip is then deleted (GOVERNANCE.md
rule 1, #93). ``manifest.json`` records each zip's URL, size, sha256 and
``Last-Modified``: the archive record of exactly which upstream bytes were read.

A failure is logged to ``data/audit/fetch_errors.json`` and the rest continue.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import tempfile
import time
import zipfile
from pathlib import Path

import requests

from irrigated_lands import config, parsers, sources
from irrigated_lands.sources import Artifact


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _session() -> requests.Session:
    # A plain session: the zips run to 850 MB, too big for the requests cache.
    s = requests.Session()
    s.headers["User-Agent"] = config.USER_AGENT
    return s


def http_date_to_iso(value: str | None) -> str:
    """``Last-Modified`` (RFC 7231) as ISO-8601 UTC; blank if absent or unparseable."""
    if not value:
        return ""
    try:
        when = _dt.datetime.strptime(value, "%a, %d %b %Y %H:%M:%S GMT").replace(
            tzinfo=_dt.UTC)
    except ValueError:
        return ""
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def download(sess: requests.Session, url: str, dest: Path) -> dict:
    """Stream ``url`` to ``dest``; return bytes, sha256 and Last-Modified. Retries."""
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            h, n = hashlib.sha256(), 0
            with sess.get(url, stream=True, timeout=config.REQUEST_TIMEOUT) as r:
                r.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
                        h.update(chunk)
                        n += len(chunk)
                expected = r.headers.get("Content-Length")
                if expected and int(expected) != n:
                    raise OSError(f"truncated: {n} of {expected} bytes")
                return {"bytes": n, "sha256": h.hexdigest(),
                        "last_modified": http_date_to_iso(r.headers.get("Last-Modified"))}
        except (requests.RequestException, OSError):
            if attempt == config.MAX_RETRIES:
                raise
            time.sleep(min(60, 5 * 2 ** attempt))
    raise RuntimeError("unreachable")


def archive_zip(art: Artifact, zip_path: Path, info: dict, retrieved_at: str) -> dict:
    """Check, extract and describe one downloaded zip; return its manifest entry."""
    if not zipfile.is_zipfile(zip_path):
        raise ValueError(f"{art.file}: not a zip")
    entry = {"name": art.name, "file": art.file, "url": art.url, "description": art.title,
             "retrieved_at": retrieved_at, "bytes": info["bytes"], "sha256": info["sha256"],
             "last_modified": info.get("last_modified", ""), "extract": art.extract,
             "layers": [], "rows": 0, "fields_not_read": {}}
    if art.extract:
        meta = art.metadata
        df = parsers.read_archive(zip_path, meta["columns"], meta["layer_pattern"])
        art.local_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = art.local_path.with_suffix(".csv.part")
        df.to_csv(tmp, index=False, lineterminator="\n")
        tmp.replace(art.local_path)
        entry["layers"] = sorted(df["layer"].unique().tolist())
        entry["rows"] = len(df)
        entry["fields_not_read"] = parsers.personal_fields(zip_path)
    return entry


def write_manifest(manifest: dict) -> None:
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def read_manifest() -> dict:
    return json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}


def fetch_all(*, names: set[str] | None = None, log=print) -> list[Artifact]:
    """Download, hash and extract every zip; refresh the manifest and fetch errors."""
    sess = _session()
    manifest = read_manifest()
    done, errors = [], []
    arts = list(sources.discover(names))
    log(f"fetching {len(arts)} zip(s)")
    for art in arts:
        try:
            # outside the repository: the zip may hold personal columns (rule 1)
            with tempfile.TemporaryDirectory(prefix="irrigated-lands-") as tmp:
                zip_path = Path(tmp) / art.file
                info = download(sess, art.url, zip_path)
                manifest[art.name] = archive_zip(art, zip_path, info, _now())
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": art.source, "name": art.name, "url": art.url,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ {art.name}: {type(err).__name__}: {err}")
            continue
        log(f"  ✓ {art.name}: {manifest[art.name]['bytes']:,} bytes, "
            f"{manifest[art.name]['rows']:,} parcel rows")
        done.append(art)
    write_manifest(manifest)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    log(f"fetched {len(done)} · errors {len(errors)}")
    return done
