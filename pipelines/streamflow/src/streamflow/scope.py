"""The streamflow scope rule (#76): which gages the seed lists and which the pipeline pulls.

**In scope by default:** every Colorado natural-channel gage with a daily-discharge
record, active or discontinued, from USGS and from every operator that the CDSS
``surfacewaterstations`` catalog re-serves (DWR, USGS, Northern Water, BOR, Aurora,
the conservancy districts, ...). A USGS gage and its DWR mirror stay two rows, one
per source, joined by ``usgs_site_no``.

**Not pulled, with the reason recorded on the station's row (``scope``):**

* ``deferred:conveyance`` -- ditches, canals, feeders, pipelines and transmountain
  tunnels measure diversions under water rights, not river flow. Deferred to the
  structures and diversions pipeline (#97), not dropped.
* ``deferred:storage`` -- DWR storage structures (reservoir records), also #97.
* ``out:non-stream`` -- springs, lakes, groundwater, storm sewers, mine tunnels and
  other non-stream site types (for DWR, a well, seep, mine or recharge structure).

Personal information (#93): for a DWR station on a well or well group the seed
withholds the name and rounds the coordinates to 0.01 degree (``coord_precision_deg``),
using ``co_pipeline_core.personal_info``; an augmentation plan's name is withheld too.
* ``out:outside-colorado`` -- CDSS also serves stations in neighboring states
  (its ``state`` field, checked against the station's coordinates).

Stations with no daily-discharge record are never enumerated: the USGS side starts
from the daily-mean discharge series, and every CDSS surface-water station is a
discharge station.

**Classification never uses the station name.** A name test misreads river gages
such as "COLO RIVER BELOW GRAND VALLEY DIV NR PALISADE" (09106150) as conveyances.
The class comes from structured fields, in this order:

1. a reviewed entry in ``data/lookups/station_class_review.csv`` (``class_basis`` = ``review``);
2. for USGS rows, the USGS site type (``usgs:<code>``);
3. for DWR rows, DWR's own telemetry ``stationType`` (``dwr-telemetry:<type>``;
   a non-stream ``structureType`` such as a well or seep overrides it), else the
   site type of the USGS gage the station is cross-linked to (``usgs-mirror:<code>``);
4. otherwise ``unclassified``, which stays **in** scope (the default) until a
   reviewer classifies it.

Pure functions only (no network). ``scripts/build_sites_seed.py`` fetches the four
catalogs and calls :func:`build_seed`.
"""
from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, defaultdict

import pandas as pd
from co_pipeline_core import personal_info

SEED_COLUMNS = ["source", "site_id", "site_name", "basin", "usgs_site_no", "dwr_station_num",
                "latitude", "longitude", "elevation_ft", "county", "division",
                "water_district", "start_date", "end_date", "operator", "station_class",
                "class_basis", "scope", "status", "notes", personal_info.PRECISION_COLUMN]

#: The CDSS catalog columns the builder requests with ``fields=`` (GOVERNANCE.md
#: rule 1, #93; ``division`` / ``waterDistrict`` for #122). Everything the rule reads.
DWR_STATION_FIELDS = personal_info.check_fields(
    ["stationNum", "abbrev", "usgsSiteId", "stationName", "dataSource", "division",
     "waterDistrict", "county", "state", "latitude", "longitude", "startDate", "endDate"],
    mixed=True)
DWR_TELEMETRY_FIELDS = personal_info.check_fields(
    ["abbrev", "stationType", "structureType"], mixed=True)

#: A row is ``active`` when its record ends within this many days of the build
#: date. A year keeps seasonal gages (operated April to October) active.
ACTIVE_WINDOW_DAYS = 365

# USGS site-type codes -> station class. Exact codes first, then the major type.
USGS_CLASS = {"ST": "river", "ST-TS": "river",
              "ST-CA": "conveyance", "ST-DCH": "conveyance", "FA-DV": "conveyance",
              "SB-TSM": "tunnel-mine"}
USGS_MAJOR_CLASS = {"LK": "lake", "SP": "spring", "GW": "groundwater", "FA": "facility",
                    "SB": "subsurface", "WE": "wetland", "ES": "estuary", "AT": "atmosphere"}

# DWR telemetry ``stationType`` -> station class.
DWR_TELEMETRY_CLASS = {"Stream Gage": "river", "Diversion Structure": "conveyance",
                       "Storage Structure": "storage", "Groundwater Level": "groundwater"}
# A few telemetry "Stream Gage" stations sit on a structure that is not a stream
# (a well, a seep, a mine portal, a recharge pit); its ``structureType`` wins.
DWR_STRUCTURE_CLASS = {"Well": "groundwater", "Well Group": "groundwater", "Seep": "spring",
                       "Spring": "spring", "Mine": "tunnel-mine", "Recharge Area": "facility",
                       "Augmentation/Replacement Plan": "facility"}
# Personal information (#93, GOVERNANCE.md): on a well structure the seed withholds
# the name and rounds the coordinates to 0.01 degree (``co_pipeline_core.personal_info``);
# an augmentation plan's name can also be a private person's, so it is withheld too.
DWR_NAME_WITHHELD_NON_WELL = {"Augmentation/Replacement Plan"}

SCOPE_FOR_CLASS = {"river": "in", "unclassified": "in",
                   "conveyance": "deferred:conveyance", "storage": "deferred:storage"}
OUT_NON_STREAM = "out:non-stream"
OUT_OF_STATE = "out:outside-colorado"

# Hydrologic unit code prefix -> basin label (longest prefix wins). Labels match
# the ones the curated 2026-06 seed used, plus the North Platte and Republican.
HUC_BASIN = {
    "1018": "North Platte", "1019": "South Platte", "1025": "Republican",
    "11": "Arkansas", "13": "Rio Grande",
    "1401": "Colorado", "1402": "Gunnison",
    "14030001": "Colorado", "1403": "Dolores-San Miguel",
    "1404": "Yampa-Green", "1405": "Yampa-Green",
    "14050005": "White", "14050006": "White", "14050007": "White",
    "1408": "San Juan",
}
# Fallback for a DWR-only station whose water district has no USGS-linked station
# to vote on its basin: the DWR water division's principal basin.
DIVISION_BASIN = {1: "South Platte", 2: "Arkansas", 3: "Rio Grande", 4: "Gunnison",
                  5: "Colorado", 6: "Yampa-Green", 7: "San Juan"}

_USGS_NO = re.compile(r"^\d{8,15}$")

# Colorado is a lat/long rectangle; a small margin absorbs coordinate rounding.
CO_LAT, CO_LON = (36.99, 41.01), (-109.07, -102.03)


def classify_usgs(site_type_code: str | None) -> str:
    """Station class for a USGS site-type code (e.g. ``ST`` -> ``river``)."""
    code = (site_type_code or "").strip()
    if code in USGS_CLASS:
        return USGS_CLASS[code]
    return USGS_MAJOR_CLASS.get(code.split("-")[0], "other")


def scope_for(station_class: str, *, colorado: bool = True) -> str:
    """The ``scope`` value for a station class (see the module docstring)."""
    if not colorado:
        return OUT_OF_STATE
    return SCOPE_FOR_CLASS.get(station_class, OUT_NON_STREAM)


def in_colorado(state: str | None, lat, lon) -> bool:
    """A CDSS station is in Colorado when its ``state`` is CO and, if it has
    coordinates, they fall inside the state's rectangle. The coordinate test
    catches stations CDSS labels CO that sit across the line (e.g. Little Snake
    River gages in Wyoming)."""
    if state != "CO":
        return False
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return True
    return CO_LAT[0] <= lat <= CO_LAT[1] and CO_LON[0] <= lon <= CO_LON[1]


def basin_for_huc(huc: str | None) -> str:
    """Basin label for a hydrologic unit code ('' when unknown)."""
    huc = (huc or "").strip()
    for n in (8, 6, 4, 2):
        if huc[:n] in HUC_BASIN and len(huc) >= n:
            return HUC_BASIN[huc[:n]]
    return ""


def status_for(end_date: str | None, as_of: _dt.date) -> str:
    """``active`` when the record ends within ``ACTIVE_WINDOW_DAYS`` of ``as_of``."""
    if not end_date:
        return "discontinued"
    end = _dt.date.fromisoformat(str(end_date)[:10])
    return "active" if (as_of - end).days <= ACTIVE_WINDOW_DAYS else "discontinued"


def _clean(s) -> str:
    return " ".join(str(s or "").split())


def _date(s) -> str:
    return str(s or "")[:10]


def _code(v) -> int | None:
    """A DWR division / water-district code as an integer; blank or ``0`` -> None."""
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return None
    return n or None


def _usgs_no(s) -> str:
    s = str(s or "").strip()
    return s if _USGS_NO.match(s) else ""


def build_seed(usgs_locations: list[dict], usgs_series: list[dict], dwr_stations: list[dict],
               dwr_telemetry: list[dict], review: pd.DataFrame | None = None,
               as_of: _dt.date | None = None) -> pd.DataFrame:
    """Apply the scope rule to the four catalogs and return the ``sites.csv`` frame.

    ``usgs_locations``: ``monitoring-locations`` features. ``usgs_series``:
    ``time-series-metadata`` features for daily-mean discharge (00060/00003).
    ``dwr_stations``: the CDSS ``surfacewaterstations`` ``ResultList``.
    ``dwr_telemetry``: the CDSS ``telemetrystation`` ``ResultList`` (active
    stations only; supplies DWR's ``stationType``). ``review``: the reviewed
    overrides (``source, site_id, station_class, note``).
    """
    as_of = as_of or _dt.date.today()
    reviewed = {}
    if review is not None and len(review):
        for r in review.fillna("").to_dict("records"):
            reviewed[(r["source"], str(r["site_id"]))] = (r["station_class"], _clean(r.get("note")))

    def apply_review(source, site_id, cls, basis):
        if (source, site_id) in reviewed:
            return reviewed[(source, site_id)][0], "review"
        return cls, basis

    # ── USGS: period of record from the daily-mean series ────────────────────
    por: dict[str, tuple[str, str]] = {}
    for f in usgs_series:
        p = f.get("properties", f) or {}
        no = str(p.get("monitoring_location_id", "")).removeprefix("USGS-")
        b, e = _date(p.get("begin")), _date(p.get("end"))
        cb, ce = por.get(no, ("", ""))
        por[no] = (min(x for x in (cb, b) if x) if (cb or b) else "",
                   max(x for x in (ce, e) if x) if (ce or e) else "")

    rows: list[dict] = []
    usgs_meta: dict[str, dict] = {}
    for f in usgs_locations:
        p = f.get("properties", {}) or {}
        no = p.get("monitoring_location_number") or str(f.get("id", "")).removeprefix("USGS-")
        if p.get("state_code") != "08" or no not in por:
            continue  # neighbor-state gage from the bounding box, or no daily discharge
        lon, lat = ((f.get("geometry") or {}).get("coordinates") or [None, None])[:2]
        code = p.get("site_type_code") or ""
        cls, basis = apply_review("usgs_nwis", no, classify_usgs(code), f"usgs:{code}")
        basin = basin_for_huc(p.get("hydrologic_unit_code"))
        start, end = por[no]
        usgs_meta[no] = {"basin": basin, "alt": p.get("altitude"), "class": classify_usgs(code),
                         "code": code, "name": _clean(p.get("monitoring_location_name"))}
        rows.append({
            "source": "usgs_nwis", "site_id": no,
            "site_name": _clean(p.get("monitoring_location_name")), "basin": basin,
            "usgs_site_no": no, "latitude": lat, "longitude": lon,
            "elevation_ft": p.get("altitude"),
            "county": (p.get("county_name") or "").removesuffix(" County").strip(),
            "start_date": start, "end_date": end, "operator": "USGS",
            "station_class": cls, "class_basis": basis, "scope": scope_for(cls),
            "status": status_for(end, as_of), "notes": "USGS stream gage" if cls == "river"
            else f"USGS site type {code}",
        })

    # ── DWR: basin by water district, voted by the USGS-linked stations ──────
    votes: dict[tuple, Counter] = defaultdict(Counter)
    for r in dwr_stations:
        no = _usgs_no(r.get("usgsSiteId"))
        if no in usgs_meta and usgs_meta[no]["basin"]:
            votes[(r.get("division"), r.get("waterDistrict"))][usgs_meta[no]["basin"]] += 1
    wd_basin = {k: c.most_common(1)[0][0] for k, c in votes.items()}

    tel = {t["abbrev"]: t for t in dwr_telemetry if t.get("abbrev")}
    for r in dwr_stations:
        abbrev = r.get("abbrev")
        if not abbrev:
            continue  # the daily endpoint is keyed by abbrev; see build_sites_seed.py
        no = _usgs_no(r.get("usgsSiteId"))
        mirror = usgs_meta.get(no)
        t = tel.get(abbrev, {})
        structure = t.get("structureType") or ""
        if structure in DWR_STRUCTURE_CLASS:
            cls = DWR_STRUCTURE_CLASS[structure]
            basis = f"dwr-telemetry:{t.get('stationType')}/{structure}"
        elif t.get("stationType") in DWR_TELEMETRY_CLASS:
            st = t["stationType"]
            cls, basis = DWR_TELEMETRY_CLASS[st], f"dwr-telemetry:{st}"
        elif mirror:
            cls, basis = mirror["class"], f"usgs-mirror:{mirror['code']}"
        else:
            cls, basis = "unclassified", "none"
        cls, basis = apply_review("dwr_cdss", abbrev, cls, basis)
        basin = ((mirror or {}).get("basin")
                 or wd_basin.get((r.get("division"), r.get("waterDistrict")))
                 or DIVISION_BASIN.get(r.get("division"), ""))
        end = _date(r.get("endDate"))
        operator = r.get("dataSource") or ""
        if no and operator == "USGS":
            note = f"DWR surface-water station; re-serves USGS {no}"
        elif no:
            note = f"DWR surface-water station ({operator}); cross-linked to USGS {no}"
        else:
            note = f"DWR surface-water station ({operator})"
        name = _clean(r.get("stationName")) or _clean((mirror or {}).get("name"))
        is_well = bool(structure) and bool(personal_info.is_well_type(pd.Series([structure])).iloc[0])
        if is_well or structure in DWR_NAME_WITHHELD_NON_WELL:
            name, note = "", f"{note}; name withheld ({structure.lower()}, #93)"
        rows.append({
            "source": "dwr_cdss", "site_id": abbrev,
            "site_name": name,
            "basin": basin, "usgs_site_no": no,
            # DWR's numeric station id (stationNum; #181), one per abbrev.
            "dwr_station_num": r.get("stationNum"),
            "latitude": r.get("latitude"), "longitude": r.get("longitude"),
            # DWR's record has no elevation: borrow the USGS gage's (same physical gage)
            "elevation_ft": (mirror or {}).get("alt"),
            "county": (r.get("county") or "").strip().title(),
            # DWR's own administrative codes (#122); USGS rows carry none.
            "division": _code(r.get("division")),
            "water_district": _code(r.get("waterDistrict")),
            "start_date": _date(r.get("startDate")), "end_date": end, "operator": operator,
            "station_class": cls, "class_basis": basis,
            "scope": scope_for(cls, colorado=in_colorado(r.get("state"), r.get("latitude"),
                                                             r.get("longitude"))),
            "status": status_for(end, as_of), "notes": note, "_well": is_well,
        })

    seed = pd.DataFrame(rows, columns=[*SEED_COLUMNS[:-1], "_well"])
    well = seed["_well"].fillna(False).astype(bool)
    seed = personal_info.generalize_coords(seed, exempt=~well).drop(columns="_well")
    seed = seed.reindex(columns=SEED_COLUMNS)
    for col in ("dwr_station_num", "division", "water_district"):
        seed[col] = pd.to_numeric(seed[col], errors="coerce").astype("Int64")
    seed = seed.sort_values(["source", "site_id"], ascending=[False, True])
    return seed.drop_duplicates(["source", "site_id"]).reset_index(drop=True)


def summarize(seed: pd.DataFrame) -> pd.DataFrame:
    """Counts by source x scope x status (the table the builder prints)."""
    return (seed.groupby(["source", "scope", "status"]).size()
            .unstack("status", fill_value=0).reset_index())
