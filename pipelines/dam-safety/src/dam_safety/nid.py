"""Cross-check DWR's dams against the USACE National Inventory of Dams (issue #146).

**Source.** The NID publishes the whole inventory as one CSV,
``https://nid.sec.usace.army.mil/api/nation/csv`` (public, no key; about 70 MB and
92,000 dams on 2026-12-09). Its first line is ``Data Last Updated:,<date>``; the
second is the header. The API has no state filter that answers quickly, so the
fetch streams the national file and keeps only Colorado rows.

**Personal information (GOVERNANCE.md, #93).** The CSV cannot select columns, and
its ``Owner Names`` column names private owners (people, not only agencies). So the
fetch keeps only :data:`NID_COLUMNS` and drops everything else *while streaming*,
before anything is written to ``data/original/``; the national file is never saved.
``Owner Names``, ``Designer Names`` and ``Website URL`` are not kept.

**Matching.** For each DWR dam, a NID record is found by, in order:

1. ``agency_id``: the NID's ``State or Federal Agency ID`` equals DWR's ``damId``
   (the NID carries DWR's id for most Colorado-sourced records);
2. ``associated_name``: several NID records share the NID ID ``nidFederalId`` (a
   main dam and its associated structures, such as dikes) and exactly one of them
   has a name that agrees with DWR's (DWR gives every embankment of a complex the
   main dam's id);
3. ``federal_id``: the NID ``Federal ID`` equals DWR's ``nidFederalId``;
4. ``nid_id``: the only NID record with that NID ID.

Matched pairs are compared on name, location (great-circle distance), dam height,
normal storage, hazard class and EAP status. Tolerances are in :data:`TOLERANCES`;
they flag a disagreement for a reader to check, they don't decide which source is
right. DWR's ``NPH`` (no public hazard) and ``N`` (not classified) have no NID
equivalent, so they are reported as ``no_equivalent``, not as disagreements.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd
from co_pipeline_core import personal_info

from dam_safety import config

NID_URL = "https://nid.sec.usace.army.mil/api/nation/csv"
STATE = "Colorado"

#: The NID columns kept (exact NID header spelling). Everything else, including
#: ``Owner Names`` and ``Designer Names``, is dropped while streaming.
NID_COLUMNS = [
    "Federal ID", "NID ID", "Dam Name", "Other Names", "Former Names",
    "State or Federal Agency ID", "Source Agency", "Is Associated Structure?",
    "State", "County", "Latitude", "Longitude", "Year Completed",
    "Dam Height (Ft)", "NID Height (Ft)", "Normal Storage (Acre-Ft)", "NID Storage (Acre-Ft)",
    "Hazard Potential Classification", "EAP Prepared", "EAP Last Revision Date",
    "State Regulated Dam", "Data Last Updated",
]
NID_DROPPED_PERSONAL = ["Owner Names", "Designer Names"]

#: Disagreement thresholds: a difference larger than ``max(abs, rel * DWR value)``.
TOLERANCES = {"distance_km": 1.0, "height_ft": (1.0, 0.05), "storage_af": (1.0, 0.05)}
SHARED_HAZARD = {"High", "Significant", "Low"}

CROSSCHECK_COLUMNS = [
    "damId", "nidFederalId", "jurisdiction", "physicalStatus", "match_status", "match_method",
    "nid_federal_id", "nid_id", "nid_source_agency", "nid_agency_id", "nid_associated_structure",
    "dwr_name", "nid_name", "name_agrees", "distance_km", "location_disagrees",
    "height_dwr_ft", "height_nid_ft", "height_disagrees",
    "storage_dwr_af", "storage_nid_af", "storage_disagrees",
    "hazard_dwr", "hazard_nid", "hazard_comparison", "eap_dwr", "eap_nid", "eap_disagrees",
]


def raw_path() -> Path:
    return config.ORIGINAL / "nid" / "nid_colorado.csv"


def check_columns() -> list[str]:
    """The kept columns, checked against the personal-information rule (names like
    ``Owner Names`` are not DWR spellings, so they are also listed explicitly)."""
    if set(NID_DROPPED_PERSONAL) & set(NID_COLUMNS):
        raise personal_info.PersonalInfoError(f"{NID_DROPPED_PERSONAL} must not be kept")
    return personal_info.check_fields(
        [re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_") for c in NID_COLUMNS],
        socrata=True, mixed=True)


def extract(lines, *, state: str = STATE) -> tuple[str, list[dict]]:
    """Stream the national CSV (an iterable of text lines): return the ``Data Last
    Updated`` date from line 1 and the ``state`` rows, each holding only
    :data:`NID_COLUMNS`. Raises if a kept column is missing from the header."""
    lines = iter(lines)
    first = next(lines)
    updated = first.split(",", 1)[1].strip() if first.startswith("Data Last Updated") else ""
    reader = csv.DictReader(lines)
    missing = [c for c in NID_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"NID CSV is missing expected column(s): {missing}")
    rows = [{c: r[c] for c in NID_COLUMNS} for r in reader if r.get("State") == state]
    return updated, rows


def fetch(sess) -> dict:
    """Download the national CSV once, keep the Colorado extract, return manifest
    fields (``sha256`` and ``bytes`` are of the full national file as served)."""
    resp = sess.get(NID_URL, timeout=config.REQUEST_TIMEOUT, stream=True)
    resp.raise_for_status()
    digest, size = hashlib.sha256(), 0

    def _lines():
        nonlocal size
        buf = b""
        for chunk in resp.iter_content(chunk_size=1 << 20):
            digest.update(chunk)
            size += len(chunk)
            buf += chunk
            *whole, buf = buf.split(b"\n")
            for line in whole:
                yield line.decode("utf-8", errors="replace") + "\n"
        if buf:
            yield buf.decode("utf-8", errors="replace")

    updated, rows = extract(_lines())
    out = raw_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=NID_COLUMNS).to_csv(out, index=False)
    return {"nid_data_last_updated": updated, "national_sha256": digest.hexdigest(),
            "national_bytes": size, "colorado_rows": len(rows)}


def load_raw(path: Path | None = None) -> pd.DataFrame | None:
    path = path or raw_path()
    if not path.exists():
        return None
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# ── comparison ───────────────────────────────────────────────────────────────

def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.replace("", np.nan), errors="coerce")


def _norm(name) -> str:
    if not isinstance(name, str):
        return ""
    s = re.sub(r"[^A-Z0-9 ]", " ", name.upper())
    s = re.sub(r"\b(DAM|RESERVOIR|RES|LAKE|NO|THE)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _names(*values) -> set[str]:
    out = set()
    for v in values:
        if isinstance(v, str):
            out |= {_norm(p) for p in re.split(r"[,;]", v) if _norm(p)}
    return out


def _names_agree(dwr: set[str], nid: set[str]) -> bool:
    """True if any DWR name equals any NID name, or one's words contain the other's
    (``WILDHORSE #1`` / ``Wildhorse``)."""
    words = [(set(x.split()), set(y.split())) for x in dwr for y in nid]
    return any(a <= b or b <= a for a, b in words if a and b)


def haversine_km(lat1, lon1, lat2, lon2):
    la1, lo1, la2, lo2 = (np.radians(pd.to_numeric(x, errors="coerce").astype(float))
                          for x in (lat1, lon1, lat2, lon2))
    a = (np.sin((la2 - la1) / 2) ** 2
         + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2)
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def _disagrees(dwr: pd.Series, nid: pd.Series, abs_tol: float, rel_tol: float) -> pd.Series:
    diff = (dwr - nid).abs()
    out = diff > np.maximum(abs_tol, rel_tol * dwr.abs())
    return out.where(dwr.notna() & nid.notna()).astype("boolean")


def _match(dams: pd.DataFrame, nid: pd.DataFrame) -> pd.DataFrame:
    """One row per DWR dam that has a ``nidFederalId`` or whose ``damId`` the NID
    carries, with the index of its NID record (or NA) and the method used."""
    by_agency = nid.reset_index().groupby("State or Federal Agency ID")["index"].agg(list)
    by_fed = nid.reset_index().groupby("Federal ID")["index"].agg(list)
    by_nid = nid.reset_index().groupby("NID ID")["index"].agg(list)
    rows = []
    for _, d in dams.iterrows():
        fid = d.get("nidFederalId")
        fid = fid if isinstance(fid, str) and fid else None
        hit, method = None, None
        agency = by_agency.get(d["damId"], [])
        shared = by_nid.get(fid, []) if fid else []
        if len(agency) == 1:
            hit, method = agency[0], "agency_id"
        elif len(shared) > 1:
            # A dam complex: DWR gives each embankment the main dam's id; the NID lists
            # them as associated structures under that NID ID. Take the one named alike.
            # An exact name first ("Granby Dike 2"), then the looser word rule.
            mine = _names(d.get("damName"), d.get("otherDamNames"))
            theirs = {i: _names(nid.at[i, "Dam Name"], nid.at[i, "Other Names"],
                                nid.at[i, "Former Names"]) for i in shared}
            for named in ([i for i in shared if mine & theirs[i]],
                          [i for i in shared if _names_agree(mine, theirs[i])]):
                if named:
                    if len(named) == 1:
                        hit, method = named[0], "associated_name"
                    break
        if hit is None and fid and len(by_fed.get(fid, [])) == 1:
            hit, method = by_fed[fid][0], "federal_id"
        elif hit is None and len(shared) == 1:
            hit, method = shared[0], "nid_id"
        if fid or hit is not None:
            rows.append({"dwr_index": d.name, "nid_index": hit, "match_method": method})
    return pd.DataFrame(rows, columns=["dwr_index", "nid_index", "match_method"])


def crosscheck(dams: pd.DataFrame, nid: pd.DataFrame) -> pd.DataFrame:
    """The cross-check table (:data:`CROSSCHECK_COLUMNS`): matched pairs, DWR dams
    with a ``nidFederalId`` the NID doesn't list (``dwr_only``), and Colorado NID
    records no DWR dam matched (``nid_only``). ``dams`` is the ``dams`` table (both
    inventories): a non-jurisdictional dam has no ``nidFederalId`` but can still
    match through ``agency_id``."""
    dams = dams.reset_index(drop=True)
    nid = nid.reset_index(drop=True)
    m = _match(dams, nid)
    d = dams.loc[m["dwr_index"]].reset_index(drop=True)
    idx = m["nid_index"]
    n = nid.reindex(idx.where(idx.notna(), -1).astype(int)).reset_index(drop=True)
    out = pd.DataFrame({
        "damId": d["damId"], "nidFederalId": d["nidFederalId"],
        "jurisdiction": d["jurisdiction"], "physicalStatus": d["physicalStatus"],
        "match_status": np.where(m["nid_index"].notna(), "matched", "dwr_only"),
        "match_method": m["match_method"],
        "nid_federal_id": n["Federal ID"], "nid_id": n["NID ID"],
        "nid_source_agency": n["Source Agency"], "nid_agency_id": n["State or Federal Agency ID"],
        "nid_associated_structure": n["Is Associated Structure?"],
        "dwr_name": d["damName"], "nid_name": n["Dam Name"],
    })
    matched = out["match_status"] == "matched"
    out["name_agrees"] = pd.Series(
        [_names_agree(_names(a, b), _names(c, e, f)) if ok else pd.NA
         for a, b, c, e, f, ok in zip(d["damName"], d.get("otherDamNames"), n["Dam Name"],
                                      n["Other Names"], n["Former Names"], matched, strict=True)],
        dtype="boolean")
    out["distance_km"] = haversine_km(d["latitude"], d["longitude"],
                                      _num(n["Latitude"]), _num(n["Longitude"])).round(3)
    out["location_disagrees"] = (out["distance_km"] > TOLERANCES["distance_km"]).where(
        out["distance_km"].notna()).astype("boolean")
    out["height_dwr_ft"] = pd.to_numeric(d["damHeight"], errors="coerce")
    out["height_nid_ft"] = _num(n["Dam Height (Ft)"])
    out["height_disagrees"] = _disagrees(out["height_dwr_ft"], out["height_nid_ft"],
                                         *TOLERANCES["height_ft"])
    out["storage_dwr_af"] = pd.to_numeric(d["normalStorage"], errors="coerce")
    out["storage_nid_af"] = _num(n["Normal Storage (Acre-Ft)"])
    out["storage_disagrees"] = _disagrees(out["storage_dwr_af"], out["storage_nid_af"],
                                          *TOLERANCES["storage_af"])
    out["hazard_dwr"], out["hazard_nid"] = d["hazardClass"], n["Hazard Potential Classification"]
    out["hazard_comparison"] = np.select(
        [~matched, out["hazard_dwr"].isna(), ~out["hazard_dwr"].isin(SHARED_HAZARD),
         out["hazard_dwr"] == out["hazard_nid"]],
        [None, "dwr_blank", "no_equivalent", "agrees"], "disagrees")
    out["eap_dwr"], out["eap_nid"] = d["eap"], n["EAP Prepared"]
    both = matched & out["eap_dwr"].notna() & (out["eap_nid"].fillna("") != "")
    out["eap_disagrees"] = (out["eap_dwr"] != out["eap_nid"]).where(both).astype("boolean")

    used = set(m["nid_index"].dropna().astype(int))
    rest = nid.loc[~nid.index.isin(used)]
    only = pd.DataFrame({
        "match_status": "nid_only",
        "nid_federal_id": rest["Federal ID"], "nid_id": rest["NID ID"],
        "nid_source_agency": rest["Source Agency"],
        "nid_agency_id": rest["State or Federal Agency ID"],
        "nid_associated_structure": rest["Is Associated Structure?"],
        "nid_name": rest["Dam Name"],
        "height_nid_ft": _num(rest["Dam Height (Ft)"]),
        "storage_nid_af": _num(rest["Normal Storage (Acre-Ft)"]),
        "hazard_nid": rest["Hazard Potential Classification"], "eap_nid": rest["EAP Prepared"],
    })
    frames = [f for f in (out, only) if len(f)]
    table = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return table.reindex(columns=CROSSCHECK_COLUMNS)


def summarize(table: pd.DataFrame) -> dict:
    """Counts for the audit report."""
    t = table
    matched = t[t["match_status"] == "matched"]
    dwr_only = t[t["match_status"] == "dwr_only"]
    nid_only = t[t["match_status"] == "nid_only"]
    active = dwr_only["physicalStatus"] == "Active"

    def n(mask) -> int:
        return int(mask.fillna(False).astype(bool).sum())

    return {
        "matched": len(matched),
        "matched_by_jurisdiction": {str(k): int(v) for k, v in
                                    matched["jurisdiction"].value_counts().items()},
        "by_method": {str(k): int(v) for k, v in matched["match_method"].value_counts().items()},
        "matched_id_differs": n((matched["nidFederalId"].notna())
                                & (matched["nidFederalId"] != matched["nid_federal_id"])
                                & (matched["nidFederalId"] != matched["nid_id"])),
        "dwr_only": len(dwr_only),
        "dwr_only_active": int(active.sum()),
        "dwr_only_active_high_or_significant": n(active & dwr_only["hazard_dwr"].isin(
            ["High", "Significant"])),
        "dwr_only_by_status": {str(k): int(v) for k, v in
                               dwr_only["physicalStatus"].fillna("(blank)").value_counts().items()},
        "nid_only": len(nid_only),
        "nid_only_associated_structures": n(nid_only["nid_associated_structure"] == "Yes"),
        "nid_only_by_agency": {str(k): int(v) for k, v in
                               nid_only["nid_source_agency"].value_counts().head(6).items()},
        "name_differs": n(~matched["name_agrees"].astype("boolean")),
        "location_over_1km": n(matched["location_disagrees"]),
        "nid_without_coordinates": n(matched["distance_km"].isna()),
        "height_disagrees": n(matched["height_disagrees"]),
        "storage_disagrees": n(matched["storage_disagrees"]),
        "hazard": {str(k): int(v) for k, v in
                   matched["hazard_comparison"].value_counts().items()},
        "hazard_crosstab": {f"{a} -> {b}": int(v) for (a, b), v in
                            matched.groupby(["hazard_dwr", "hazard_nid"], dropna=False)
                            .size().items() if a != b},
        "eap_disagrees": n(matched["eap_disagrees"]),
    }


def markdown(s: dict, updated: str = "") -> list[str]:
    """The audit-report section."""
    hz = s["hazard"]
    return [
        "", "## National Inventory of Dams cross-check (#146)", "",
        (f"USACE NID, Colorado records{f' (NID data last updated {updated})' if updated else ''}; "
         "row-level detail in `data/audit/nid_crosscheck.csv`."), "",
        (f"- Matched: **{s['matched']:,}** ("
         + ", ".join(f"{k} {v:,}" for k, v in s["matched_by_jurisdiction"].items())
         + "; by " + ", ".join(f"{k} {v:,}" for k, v in s["by_method"].items())
         + f"); DWR's `nidFederalId` differs from the matched record's id: "
           f"{s['matched_id_differs']}"),
        (f"- DWR `nidFederalId` not in the NID: **{s['dwr_only']:,}** "
         f"({', '.join(f'{k} {v:,}' for k, v in s['dwr_only_by_status'].items())}); "
         f"active high- or significant-hazard among them: "
         f"**{s['dwr_only_active_high_or_significant']}**"),
        (f"- NID Colorado records no DWR dam matched: **{s['nid_only']:,}** (associated "
         f"structures such as dikes: {s['nid_only_associated_structures']:,}; by source "
         f"agency: {', '.join(f'{k} {v:,}' for k, v in s['nid_only_by_agency'].items())})"),
        (f"- Disagreements among matched pairs: name {s['name_differs']:,} · location over "
         f"{TOLERANCES['distance_km']:g} km {s['location_over_1km']:,} · height "
         f"{s['height_disagrees']:,} · normal storage {s['storage_disagrees']:,} · hazard "
         f"{hz.get('disagrees', 0):,} (DWR NPH/N, no NID equivalent: "
         f"{hz.get('no_equivalent', 0):,}; no DWR class: {hz.get('dwr_blank', 0):,}) · EAP "
         f"{s['eap_disagrees']:,}"),
    ]


def write_table(table: pd.DataFrame) -> Path:
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    out = config.AUDIT / "nid_crosscheck.csv"
    table.to_csv(out, index=False)
    return out


def demo_lines(path: Path) -> io.StringIO:
    """A saved (trimmed) national CSV as a line stream, for the offline demo."""
    return io.StringIO(Path(path).read_text(encoding="utf-8"))
