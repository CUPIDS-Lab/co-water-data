"""Parsers: a saved REST response or a zipped shapefile -> one tidy table.

Both are offline: they read files under ``data/original/`` and never touch the
network. The DBF reader is a small standard-library implementation (dBase III
fixed-width records) so the pipeline needs no GIS stack to read boundary
attributes; the geometry stays in the archived zip.
"""
from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

import pandas as pd

from dwr_reference import schema


# ── REST ─────────────────────────────────────────────────────────────────────
def parse_rest(path: Path, fields: list[str]) -> pd.DataFrame:
    """One DWR REST response -> a frame with exactly ``fields`` as columns.

    Raises if the response is not a complete single page (``ResultCount`` must equal
    the rows returned and ``PageCount`` must be 1), so a truncated pull can never
    replace a committed lookup with a partial one.
    """
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"{path.name}: not a DWR REST result (no ResultList)")
    rows = doc["ResultList"]
    count, pages = doc.get("ResultCount"), doc.get("PageCount", 1)
    if pages != 1 or (count is not None and count != len(rows)):
        raise ValueError(f"{path.name}: incomplete page (ResultCount={count}, "
                         f"rows={len(rows)}, PageCount={pages})")
    unknown = sorted({k for r in rows for k in r} - set(fields))
    if unknown:
        raise ValueError(f"{path.name}: unrequested field(s) in response: {unknown}")
    return _frame(rows, fields)


def _text(value):
    """Normalize line breaks inside a text value to ``\n``. DWR descriptions carry
    Windows ``\r\n``; the repository stores text with LF line endings, so a CR left
    in a committed CSV would be rewritten by git and break the CSV's checksum."""
    if isinstance(value, str) and "\r" in value:
        return value.replace("\r\n", "\n").replace("\r", "\n")
    return value


def _frame(records: list[dict], columns: list[str]) -> pd.DataFrame:
    """Build a frame column by column so types survive nulls: integer-valued columns
    become nullable ``Int64`` (``endIyr`` is null for open-ended codes, and must not
    turn into ``2010.0``); leading-zero codes (``gnisId``) stay text."""
    data = {}
    for col in columns:
        vals = [_text(r.get(col)) for r in records]
        present = [v for v in vals if v is not None]
        if col in schema.TEXT_CODES:
            data[col] = pd.array(vals, dtype="string")
        elif present and all(isinstance(v, int) and not isinstance(v, bool) for v in present):
            data[col] = pd.array(vals, dtype="Int64")
        else:
            data[col] = pd.Series(vals, dtype=object)
    return pd.DataFrame(data, columns=columns)


# ── GIS (zipped shapefile) ───────────────────────────────────────────────────
def read_dbf(raw: bytes) -> tuple[list[tuple[str, str, int, int]], list[dict]]:
    """Read a dBase III table -> (field specs, rows). Deleted records are skipped.

    Field types: ``C`` text, ``N``/``F`` numbers (int when no decimals), ``D`` date
    (``YYYYMMDD`` -> ``YYYY-MM-DD``), ``L`` logical. Blank values become ``None``.
    """
    n_rec, header_len, rec_len = struct.unpack("<4xIHH", raw[:12])
    fields: list[tuple[str, str, int, int]] = []
    off = 32
    while raw[off] != 0x0D:
        name = raw[off:off + 11].split(b"\0", 1)[0].decode("ascii")
        fields.append((name, chr(raw[off + 11]), raw[off + 16], raw[off + 17]))
        off += 32
    rows = []
    for i in range(n_rec):
        rec = raw[header_len + i * rec_len: header_len + (i + 1) * rec_len]
        if rec[:1] == b"*":
            continue
        pos, row = 1, {}
        for name, ftype, length, dec in fields:
            text = rec[pos:pos + length].decode("latin-1").strip()
            pos += length
            row[name] = _dbf_value(text, ftype, dec)
        rows.append(row)
    return fields, rows


def _dbf_value(text: str, ftype: str, dec: int):
    if text == "" or set(text) <= {"*"}:
        return None
    if ftype == "N" and dec == 0:
        return int(float(text))
    if ftype in ("N", "F"):
        return float(text)
    if ftype == "D":
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}" if len(text) == 8 else None
    if ftype == "L":
        return text.upper() in ("T", "Y")
    return text


def shapefile_members(zip_path: Path) -> dict[str, str]:
    """Map extension -> member name for the shapefile parts in a zip."""
    with zipfile.ZipFile(zip_path) as zf:
        return {Path(n).suffix.lower(): n for n in zf.namelist()
                if not n.endswith("/") and Path(n).suffix.lower() in
                {".shp", ".shx", ".dbf", ".prj", ".cpg"}}


def read_prj(zip_path: Path) -> str:
    """The coordinate reference system (WKT) the shapefile declares, or ''."""
    members = shapefile_members(zip_path)
    if ".prj" not in members:
        return ""
    with zipfile.ZipFile(zip_path) as zf:
        return zf.read(members[".prj"]).decode("latin-1").strip()


def parse_boundary(zip_path: Path, layer: str) -> pd.DataFrame:
    """The attribute table of one boundary layer, renamed to the REST vocabulary."""
    spec = schema.BOUNDARY_TABLES[layer]
    members = shapefile_members(zip_path)
    if ".dbf" not in members:
        raise ValueError(f"{Path(zip_path).name}: no .dbf attribute table in the zip")
    with zipfile.ZipFile(zip_path) as zf:
        _fields, rows = read_dbf(zf.read(members[".dbf"]))
    cols = spec["columns"]
    missing = [c for c in cols if rows and c not in rows[0]]
    if missing:
        raise ValueError(f"{Path(zip_path).name}: attribute column(s) missing: {missing}")
    df = _frame([{out: r.get(src) for src, out in cols.items()} for r in rows],
                list(cols.values()))
    return df.sort_values(spec["key"]).reset_index(drop=True)
