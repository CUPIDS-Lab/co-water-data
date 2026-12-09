"""Audit: integrity of the joins, boundary-vs-REST reconciliation, version check.

- ``integrity``          — the foreign keys downstream joins rely on (every
  district's division exists; every stream's district exists; every stream's
  parent stream exists). A failure here is gating (pipeline exit 2).
- ``reconcile_boundaries`` — do the boundary shapefiles describe the same
  divisions, districts and basins as the REST tables? Informational: the
  shapefiles date from 1996-2016 and DWR's names drift (``W - Y`` vs ``W-Y``).
- ``version_check``      — compare this run with the committed lookups in
  ``data/lookups/`` and list every added, removed or changed row, plus any boundary
  zip whose bytes changed. A difference in live mode is pipeline exit 4: regenerate
  the lookups with ``scripts/build_reference_seed.py`` and review the diff.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path

import pandas as pd
from co_pipeline_core import audit as _coreaudit

from dwr_reference import clean, config, schema


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    """What the fetch left in ``data/original/`` (JSON via the shared profiler + the zips)."""
    report = _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)
    zips = sorted(config.GIS_DIR.glob("*.zip")) if config.GIS_DIR.exists() else []
    lines = ["", f"- Boundary zips: **{len(zips)}**", ""]
    lines += [f"  - `{z.name}` · {z.stat().st_size:,} bytes" for z in zips]
    return report + "\n".join(lines) + "\n"


# ── integrity ────────────────────────────────────────────────────────────────
def _check(name: str, bad: list) -> dict:
    return {"check": name, "ok": not bad, "failures": len(bad), "examples": bad[:5]}


def integrity(frames: dict[str, pd.DataFrame]) -> list[dict]:
    """Foreign-key checks across the REST tables (only those present in ``frames``)."""
    out = []
    div, wd, net = (frames.get(k) for k in ("waterdivision", "waterdistrict", "stream_network"))
    if div is not None and wd is not None:
        known = set(div["division"])
        out.append(_check("waterdistrict.division in waterdivision",
                          sorted({int(d) for d in wd["division"] if d not in known})))
    if wd is not None and net is not None:
        pairs = set(zip(wd["division"], wd["waterDistrict"]))
        bad = {(int(a), int(b)) for a, b in zip(net["division"], net["waterDistrict"])
               if (a, b) not in pairs}
        out.append(_check("stream_network (division, waterDistrict) in waterdistrict", sorted(bad)))
    if net is not None:
        streams = set(net["gnisId"])
        parents = net["TributaryToGnisId"].dropna()
        out.append(_check("stream_network.TributaryToGnisId in stream_network.gnisId",
                          sorted({p for p in parents if p not in streams})))
    return out


# ── boundaries vs REST ───────────────────────────────────────────────────────
def _norm(name) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def _compare(name: str, rest: set, gis: set) -> dict:
    return {"check": name, "ok": rest == gis, "rest_only": sorted(rest - gis),
            "gis_only": sorted(gis - rest), "rest": len(rest), "gis": len(gis)}


def reconcile_boundaries(frames: dict[str, pd.DataFrame]) -> list[dict]:
    out = []
    pairs = [
        ("water divisions (division)", "waterdivision", "boundary_water_divisions",
         lambda d: {int(x) for x in d["division"]}),
        ("water districts (division, waterDistrict)", "waterdistrict", "boundary_water_districts",
         lambda d: {(int(a), int(b)) for a, b in zip(d["division"], d["waterDistrict"])}),
        ("designated basins (name)", "designatedbasin", "boundary_designated_basins",
         lambda d: {_norm(n) for n in d["designatedBasinName"]}),
        ("groundwater management districts (name)", "managementdistrict",
         "boundary_management_districts",
         lambda d: {_norm(n) for n in d["managementDistrictName"]} - {"UNKNOWN"}),
    ]
    for label, rest, gis, key in pairs:
        if rest in frames and gis in frames:
            out.append(_compare(label, key(frames[rest]), key(frames[gis])))
    return out


# ── version check ────────────────────────────────────────────────────────────
def version_check(processed: Path | None = None, lookups: Path | None = None,
                  tables: list[str] | None = None) -> list[dict]:
    """Diff each processed table against the committed lookup of the same name."""
    processed, lookups = Path(processed or config.PROCESSED), Path(lookups or config.LOOKUPS)
    committed_manifest = _manifest(lookups)
    new_manifest = _manifest(processed)
    out = []
    for name in tables or schema.ALL_TABLES:
        have_new = (processed / f"{name}.csv").exists()
        have_old = (lookups / f"{name}.csv").exists()
        row = {"table": name, "status": "unchanged", "added": 0, "removed": 0, "changed": 0,
               "columns_changed": False, "raw_changed": False, "examples": []}
        if not have_new:
            row["status"] = "not in this run"
            out.append(row)
            continue
        if not have_old:
            row["status"] = "new"
            out.append(row)
            continue
        new, old = clean.read_table(name, processed), clean.read_table(name, lookups)
        key = schema.key_of(name)
        if list(new.columns) != list(old.columns):
            row["columns_changed"] = True
        n, o = new.set_index(key), old.set_index(key)
        added, removed = n.index.difference(o.index), o.index.difference(n.index)
        both = n.index.intersection(o.index)
        cols = [c for c in n.columns if c in o.columns]
        diff = (n.loc[both, cols] != o.loc[both, cols]).any(axis=1)
        changed = list(diff[diff].index)
        row.update(added=len(added), removed=len(removed), changed=len(changed),
                   examples=[str(k) for k in (list(added) + list(removed) + changed)[:5]])
        old_raw = committed_manifest.get(name, {}).get("raw_sha256")
        new_raw = new_manifest.get(name, {}).get("raw_sha256")
        if name.startswith("boundary_") and old_raw and new_raw and old_raw != new_raw:
            row["raw_changed"] = True   # geometry can change without any attribute change
        if row["added"] or row["removed"] or row["changed"] or row["columns_changed"] \
                or row["raw_changed"]:
            row["status"] = "changed"
        out.append(row)
    return out


def _manifest(directory: Path) -> dict:
    p = Path(directory) / "manifest.csv"
    if not p.exists():
        return {}
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    return {r["table"]: r for r in df.to_dict("records")}


# ── summary ──────────────────────────────────────────────────────────────────
def summary(frames: dict[str, pd.DataFrame], checks: list[dict], recon: list[dict],
            versions: list[dict]) -> str:
    """Markdown report → ``data/audit/summary-<ts>.md`` (also returned)."""
    L = [f"# dwr-reference audit — {_ts()}", "", "## Tables", "",
         "| table | rows | columns |", "|---|--:|---|"]
    for name in schema.ALL_TABLES:
        if name in frames:
            df = frames[name]
            L.append(f"| `{name}` | {len(df):,} | {', '.join(df.columns)} |")
    L += ["", "## Join integrity (gating)", "", "| check | result | failures | examples |",
          "|---|---|--:|---|"]
    for c in checks:
        L.append(f"| {c['check']} | {'ok' if c['ok'] else 'FAIL'} | {c['failures']} "
                 f"| {', '.join(map(str, c['examples']))} |")
    L += ["", "## Boundary shapefiles vs REST (informational)", "",
          "| layer | REST | GIS | match | only in REST | only in GIS |", "|---|--:|--:|---|---|---|"]
    for r in recon:
        L.append(f"| {r['check']} | {r['rest']} | {r['gis']} | {'yes' if r['ok'] else 'no'} "
                 f"| {', '.join(map(str, r['rest_only']))} | {', '.join(map(str, r['gis_only']))} |")
    L += ["", "## Version check vs committed lookups", "",
          "| table | status | added | removed | changed | examples |", "|---|---|--:|--:|--:|---|"]
    for v in versions:
        flags = " (columns changed)" if v["columns_changed"] else ""
        flags += " (zip bytes changed)" if v["raw_changed"] else ""
        L.append(f"| `{v['table']}` | {v['status']}{flags} | {v['added']} | {v['removed']} "
                 f"| {v['changed']} | {', '.join(v['examples'])} |")
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    (config.AUDIT / "reference_changes.json").write_text(json.dumps(versions, indent=2) + "\n")
    return text
