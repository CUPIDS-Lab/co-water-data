"""CDSS climate station ↔ NRCS AWDB station crosswalk (issue #80).

The CDSS climate API re-serves NRCS snow data: every catalog record with
``dataSource = NRCS`` is a SNOTEL site or a snow course that the snowpack pipeline
(#11) pulls directly from the NRCS AWDB API. This module matches the two
station lists so the overlap is explicit. It is stdlib-only and does no I/O:
``scripts/build_snotel_crosswalk.py`` fetches the two catalogs and writes
``data/lookups/snotel_crosswalk.csv``.

How a CDSS ``siteId`` is matched (in this order):

1. **Snow course code** (``05L05``: two digits, a letter, two digits). The code
   *is* the AWDB snow-course station id, so it is matched exactly to
   ``<code>:CO:SNOW`` (``match_method = "id"``).
2. **SNOTEL legacy code** (``05M07S``: the same shape plus ``S``). AWDB keys
   SNOTEL sites by a different number (``303:CO:SNTL``) and does not carry the
   legacy code, so these are matched by **normalized name** to an AWDB SNOTEL
   station within ``MAX_KM`` of the CDSS coordinates (``"name_distance"``). If the
   CDSS record has no coordinates, a name that matches exactly one AWDB SNOTEL is
   accepted (``"name_only"``). With no name match, the nearest SNOTEL within
   ``NEAREST_ONLY_KM`` is accepted and flagged for review (``"distance_only"``).
3. **GHCN-Daily id** (``USS0005M08S``: ``USS00`` + a legacy SNOTEL code). GHCN
   files a site's older snow-course record under the id of the SNOTEL that later
   replaced it. If the CDSS record starts before that SNOTEL began and AWDB has the
   snow course (the code without ``S``), the record is the snow course
   (``"ghcn_id"``, AWDB network ``SNOW``); otherwise it takes the SNOTEL match of
   the CDSS record listed under the legacy code, else rule 2.

Anything else is listed with an empty AWDB side (``"unmatched"``).

Thresholds. CDSS coordinates for NRCS sites are often rounded to 0.01° (about
1 km), and snow-course coordinates can differ from AWDB's by up to about 2.5 km
even when the id is identical, so ``MAX_KM = 2.0`` accepts a same-name SNOTEL while
staying well below the spacing between distinct same-name sites. Distance is
reported for every pair with coordinates on both sides, as a check, but never
overrides an exact snow-course id.
"""
from __future__ import annotations

import math
import re

MAX_KM = 2.0            # same-name SNOTEL must be within this distance
NEAREST_ONLY_KM = 0.5   # no name match: accept the nearest SNOTEL only this close

SNOW_COURSE_RE = re.compile(r"^\d{2}[A-Z]\d{2}$")
SNOTEL_CODE_RE = re.compile(r"^\d{2}[A-Z]\d{2}S$")
GHCN_SNOTEL_RE = re.compile(r"^USS00(\d{2}[A-Z]\d{2}S)$")

AWDB_TO_SNOWPACK = {"SNTL": "nrcs_snotel", "SNOW": "nrcs_snowcourse"}

COLUMNS = [
    "cdss_site_id", "cdss_site_id_network", "cdss_site_name", "cdss_start_date",
    "cdss_end_date", "awdb_triplet", "awdb_network", "awdb_site_name",
    "snowpack_source", "in_snowpack_seed", "in_climate_seed", "match_method",
    "name_match", "distance_km", "notes",
]


def norm_name(name: str | None) -> str:
    """Case- and punctuation-insensitive station name (``"Lake Irwin"`` ==
    ``"LAKE IRWIN"``, ``"Mc Clure Pass"`` == ``"McClure Pass"``)."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _dist(a: dict, b: dict):
    la, lo = _num(a.get("latitude")), _num(a.get("longitude"))
    lb, lob = _num(b.get("latitude")), _num(b.get("longitude"))
    if None in (la, lo, lb, lob):
        return None
    return haversine_km(la, lo, lb, lob)


def nrcs_cdss_stations(catalog: list[dict]) -> list[dict]:
    """The ``dataSource = NRCS`` records of a CDSS ``climatestations`` ResultList,
    one per ``stationNum`` (a station has several period-of-record records; keep
    the widest dates and the first non-empty name and coordinates)."""
    by_id: dict[str, dict] = {}
    for r in catalog:
        if (r.get("dataSource") or "").strip().upper() != "NRCS" or r.get("stationNum") is None:
            continue
        sid = str(r["stationNum"])
        rec = {
            "cdss_site_id": sid,
            "cdss_site_id_network": (r.get("siteId") or "").strip(),
            "cdss_site_name": (r.get("stationName") or "").strip(),
            "cdss_start_date": (r.get("startDate") or "")[:10],
            "cdss_end_date": (r.get("endDate") or "")[:10],
            "latitude": r.get("latitude"),
            "longitude": r.get("longitude"),
        }
        cur = by_id.get(sid)
        if cur is None:
            by_id[sid] = rec
            continue
        starts = [d for d in (cur["cdss_start_date"], rec["cdss_start_date"]) if d]
        cur["cdss_start_date"] = min(starts) if starts else ""
        cur["cdss_end_date"] = max(cur["cdss_end_date"], rec["cdss_end_date"])
        for k in ("cdss_site_id_network", "cdss_site_name", "latitude", "longitude"):
            if cur[k] in (None, "") and rec[k] not in (None, ""):
                cur[k] = rec[k]
    return sorted(by_id.values(), key=lambda r: int(r["cdss_site_id"]))


def _match_snotel(rec: dict, sntl: list[dict]):
    """Rule 2: name + distance against AWDB SNOTEL stations."""
    same = [s for s in sntl if norm_name(s.get("name")) == norm_name(rec["cdss_site_name"])]
    has_xy = _num(rec.get("latitude")) is not None and _num(rec.get("longitude")) is not None
    if same and has_xy:
        best = min(same, key=lambda s: _dist(rec, s) if _dist(rec, s) is not None else 1e9)
        d = _dist(rec, best)
        if d is not None and d <= MAX_KM:
            return best, "name_distance"
    if same and not has_xy and len(same) == 1:
        return same[0], "name_only"
    if has_xy and sntl:
        best = min(sntl, key=lambda s: _dist(rec, s) if _dist(rec, s) is not None else 1e9)
        d = _dist(rec, best)
        if d is not None and d <= NEAREST_ONLY_KM:
            return best, "distance_only"
    return None, "unmatched"


def build_crosswalk(catalog: list[dict], awdb_stations: list[dict],
                    snowpack_seed: set[str] | None = None,
                    climate_seed: set[str] | None = None) -> list[dict]:
    """Match every NRCS station in the CDSS catalog to an AWDB station.

    ``awdb_stations`` is the AWDB ``stations`` response for ``*:CO:SNTL`` and
    ``*:CO:SNOW`` (include discontinued stations: ``activeOnly=false``).
    ``snowpack_seed`` / ``climate_seed`` are the triplets in the snowpack
    ``sites.csv`` and the stationNums in this pipeline's ``stations.csv``. Returns
    one dict per CDSS NRCS station, in ``COLUMNS`` order, sorted by ``cdss_site_id``.
    """
    snowpack_seed = snowpack_seed or set()
    climate_seed = climate_seed or set()
    sntl = [s for s in awdb_stations if s.get("networkCode") == "SNTL"]
    snow = {s["stationId"]: s for s in awdb_stations if s.get("networkCode") == "SNOW"}
    stations = nrcs_cdss_stations(catalog)

    # pass 1: snow-course ids and SNOTEL legacy codes
    matched: dict[str, tuple[dict | None, str]] = {}
    for rec in stations:
        code = rec["cdss_site_id_network"]
        if SNOW_COURSE_RE.match(code):
            hit = snow.get(code)
            matched[rec["cdss_site_id"]] = (hit, "id" if hit else "unmatched")
        elif SNOTEL_CODE_RE.match(code):
            matched[rec["cdss_site_id"]] = _match_snotel(rec, sntl)
    # pass 2: GHCN-Daily ids → the predecessor snow course, else the SNOTEL twin
    by_code = {r["cdss_site_id_network"]: r["cdss_site_id"] for r in stations}
    for rec in stations:
        if rec["cdss_site_id"] in matched:
            continue
        m = GHCN_SNOTEL_RE.match(rec["cdss_site_id_network"])
        if not m:
            matched[rec["cdss_site_id"]] = (None, "unmatched")
            continue
        twin = by_code.get(m.group(1))
        sntl_hit = matched.get(twin, (None, "unmatched"))[0] if twin else None
        if sntl_hit is None:
            sntl_hit, _ = _match_snotel(rec, sntl)
        course = snow.get(m.group(1)[:-1])
        sntl_begin = (sntl_hit or {}).get("beginDate", "")[:10]
        if course and rec["cdss_start_date"] and (not sntl_begin or rec["cdss_start_date"] < sntl_begin):
            matched[rec["cdss_site_id"]] = (course, "ghcn_id")
        elif sntl_hit:
            matched[rec["cdss_site_id"]] = (sntl_hit, "ghcn_id")
        else:
            matched[rec["cdss_site_id"]] = (None, "unmatched")

    out = []
    for rec in stations:
        hit, method = matched[rec["cdss_site_id"]]
        d = _dist(rec, hit) if hit else None
        notes = []
        m = GHCN_SNOTEL_RE.match(rec["cdss_site_id_network"])
        if m:
            twin = by_code.get(m.group(1))
            if hit and hit.get("networkCode") == "SNOW":
                notes.append(f"GHCN-Daily id of SNOTEL {m.group(1)}; record predates it "
                             "and is the snow course")
            else:
                notes.append(f"GHCN-Daily id; same SNOTEL as CDSS {twin}" if twin
                             else "GHCN-Daily id")
        if method == "distance_only":
            notes.append("matched by distance only; review")
        if hit and d is not None and d > MAX_KM:
            notes.append(f"coordinates differ by {d:.1f} km; id match is authoritative")
        triplet = hit.get("stationTriplet") if hit else ""
        net = hit.get("networkCode") if hit else ""
        out.append({
            "cdss_site_id": rec["cdss_site_id"],
            "cdss_site_id_network": rec["cdss_site_id_network"],
            "cdss_site_name": rec["cdss_site_name"],
            "cdss_start_date": rec["cdss_start_date"],
            "cdss_end_date": rec["cdss_end_date"],
            "awdb_triplet": triplet or "",
            "awdb_network": net or "",
            "awdb_site_name": (hit.get("name") or "") if hit else "",
            "snowpack_source": AWDB_TO_SNOWPACK.get(net, "") if hit else "",
            "in_snowpack_seed": bool(triplet) and triplet in snowpack_seed,
            "in_climate_seed": rec["cdss_site_id"] in climate_seed,
            "match_method": method,
            "name_match": bool(hit) and norm_name(hit.get("name")) == norm_name(rec["cdss_site_name"]),
            "distance_km": "" if d is None else round(d, 2),
            "notes": "; ".join(notes),
        })
    return out


def awdb_unmatched(rows: list[dict], awdb_stations: list[dict]) -> list[dict]:
    """AWDB stations no CDSS NRCS record maps to (served by AWDB only)."""
    used = {r["awdb_triplet"] for r in rows if r["awdb_triplet"]}
    return [s for s in awdb_stations if s.get("stationTriplet") not in used]
