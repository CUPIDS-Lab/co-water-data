"""Divisions 4-7 from DWR REST: ``structures/parcelusets`` by water district (#161).

DWR's REST endpoint ``structures/parcelusets`` serves the CDSS irrigated parcels from
the same database as the geodatabases: one row per parcel per surface-water structure
(ditch) that can deliver to it, per mapped year, with crop, irrigation method, the
parcel's acres and the acres prorated over its ditches. It was the only source for
Divisions 4-7 (District 47 included) until their geodatabases were found on the file
server (2026-12-16); it is kept as the ``parcel_uses`` tables, and :func:`crosscheck`
now compares it with those geodatabases parcel by parcel, division by division.

The endpoint requires ``wdid`` but accepts a wildcard, so ``wdid=38*`` returns every
structure of water district 38 in one call: about 41 calls for the four divisions
(244,241 rows on 2026-12-09). ``fields`` leaves out ``structureName`` (refused
here: a structure's name can be a person's) and includes ``parcelId``, DWR's parcel ID,
the same number as the geodatabase ``PARCEL_ID`` (#193; authoritative IDs are
published, #178); the list goes through ``personal_info.check_fields``. A key (``CDSS_API_KEY``) raises the daily limits but
is not needed for this volume.

Districts in ``crosscheck_districts`` (District 3) are pulled to the same raw tree and
used only by :func:`crosscheck`, which matches REST rows parcel by parcel with the
geodatabase on (ditch WDID, year, parcel ID): ``acresTotal`` must equal the parcel's
acres and ``acresProrated`` those acres divided by its number of ditch WDIDs. On
2026-12-09 all 15,309 rows of District 3's first page matched, with equal acres. The
audit runs the same check on every published division (4-7) against its geodatabase.

DWR answers 404 for a query with zero records and 403 once the daily limit is spent.
A 404 is recorded as an empty district; a 403 or any other failure is logged to
``data/audit/fetch_errors_rest.json``, and :func:`load` then refuses to build a
table that would silently lack a district.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode, urlparse

import pandas as pd
from co_pipeline_core import fetch as _corefetch
from co_pipeline_core import personal_info, reference
from co_pipeline_core.provenance import sha256_file

from irrigated_lands import config, schema

REST = "rest"


class LimitReached(Exception):
    """HTTP 403: the CDSS daily limit is spent."""


class MissingDistricts(Exception):
    """A configured water district has no recorded pull (fetch failed)."""


@dataclass(frozen=True)
class Request:
    """One water district's pull."""

    water_district: int
    division: int
    purpose: str          # "publish" | "crosscheck"

    @property
    def name(self) -> str:
        return f"wd{self.water_district:02d}"

    def page_path(self, page: int) -> Path:
        return config.PARCEL_USES_DIR / self.purpose / f"{self.name}_p{page}.json"


def fields(cfg: dict | None = None) -> list[str]:
    """The REST columns requested, checked by ``personal_info.check_fields``.
    ``structureName`` is refused too: a structure's name can be a person's name."""
    cfg = cfg or config.load_sources_config()
    cols = personal_info.check_fields(list(cfg[REST]["fields"]))
    if "structureName" in cols:
        raise personal_info.PersonalInfoError("structureName must not be fetched")
    return cols


def requests_for(cfg: dict | None = None) -> list[Request]:
    """Every water district of the configured divisions, then the cross-check ones."""
    cfg = cfg or config.load_sources_config()
    rest = cfg[REST]
    wd = reference.load("waterdistrict")[["division", "waterDistrict"]].dropna()
    div_of = dict(zip(wd["waterDistrict"].astype(int), wd["division"].astype(int), strict=True))
    divisions = {int(d) for d in rest["divisions"]}
    out = [Request(w, div_of[w], "publish") for w in sorted(div_of) if div_of[w] in divisions]
    out += [Request(int(w), div_of[int(w)], "crosscheck")
            for w in rest.get("crosscheck_districts", [])]
    return out


def page_url(req: Request, page: int, cfg: dict | None = None) -> str:
    cfg = cfg or config.load_sources_config()
    rest = cfg[REST]
    q = {"format": "json", "wdid": f"{req.water_district:02d}*",
         "fields": ",".join(fields(cfg)), "pageSize": int(rest["page_size"]),
         "pageIndex": page}
    return f"{rest['base_url'].rstrip('/')}/{rest['endpoint'].strip('/')}/?{urlencode(q, safe='*,')}"


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def session(api_key: str | None = None):
    """A plain ``requests`` session with the generic User-Agent and, when a key is set,
    the ``Token`` header on requests to the CDSS host only (dropped off-host)."""
    import requests
    from requests.auth import AuthBase

    key = config.cdss_api_key() if api_key is None else api_key
    host = _corefetch.CDSS_HOST

    class _Session(requests.Session):
        def rebuild_auth(self, prepared, response):
            super().rebuild_auth(prepared, response)
            if urlparse(prepared.url).hostname != host:
                prepared.headers.pop("Token", None)

    class _CdssToken(AuthBase):
        def __call__(self, r):
            if urlparse(r.url).hostname == host:
                r.headers["Token"] = key
            return r

    sess = _Session()
    sess.headers.update({"User-Agent": config.USER_AGENT})
    if key:
        sess.auth = _CdssToken()
    return sess


def check_payload(content: bytes) -> dict:
    """Parse a body; raise ``ValueError`` unless it is a DWR result page."""
    try:
        doc = json.loads(content)
    except ValueError as err:
        raise ValueError(f"not JSON ({content[:80]!r})") from err
    if not isinstance(doc, dict) or "ResultList" not in doc:
        raise ValueError(f"unexpected body ({content[:120]!r})")
    return doc


def minimize(doc: dict, cols: list[str]) -> dict:
    """Keep only the requested columns in every row (belt and braces for the personal-information rule)."""
    keep = set(cols)
    doc = dict(doc)
    doc["ResultList"] = [{k: v for k, v in row.items() if k in keep}
                         for row in doc["ResultList"]]
    return doc


def _get(sess, url: str):
    resp = _corefetch.get_with_retry(sess, url, max_retries=config.MAX_RETRIES,
                                     timeout=config.REQUEST_TIMEOUT,
                                     retry_codes=(429, 500, 502, 503))
    if resp.status_code == 403:
        raise LimitReached(f"HTTP 403: {resp.text[:80].strip()} (the CDSS daily "
                           "request or row limit is spent; retry tomorrow)")
    if resp.status_code != 404:
        resp.raise_for_status()
    time.sleep(config.RATE_LIMIT_SECONDS)
    return resp


def read_manifest() -> dict:
    p = config.PARCEL_USES_MANIFEST
    return json.loads(p.read_text()) if p.exists() else {}


def write_manifest(manifest: dict) -> None:
    config.PARCEL_USES_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    config.PARCEL_USES_MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def _record(manifest: dict, req: Request, page: int, path: Path | None, rows: int,
            url: str, cfg: dict) -> None:
    key = f"{req.purpose}/{req.name}_p{page}"
    manifest[key] = {"purpose": req.purpose, "water_district": req.water_district,
                     "division": req.division, "page": page, "url": url, "rows": rows,
                     "retrieved_at": _now(), "license": cfg[REST]["license"],
                     "file": path.name if path else "",
                     "bytes": path.stat().st_size if path else 0,
                     "sha256": sha256_file(path) if path else ""}


def fetch_request(sess, req: Request, manifest: dict, cfg: dict) -> int:
    """Download every page of one district; return the rows saved (0 on a 404)."""
    cols = fields(cfg)
    page, pages, rows = 1, 1, 0
    while page <= pages:
        url = page_url(req, page, cfg)
        resp = _get(sess, url)
        if resp.status_code == 404:          # DWR: zero records
            _record(manifest, req, page, None, 0, url, cfg)
            return rows
        doc = minimize(check_payload(resp.content), cols)
        path = req.page_path(page)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.part")
        tmp.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
        tmp.replace(path)
        n = len(doc["ResultList"])
        _record(manifest, req, page, path, n, url, cfg)
        rows += n
        pages = int(doc.get("PageCount") or 1)
        page += 1
    return rows


def fetch_all(*, log=print, cfg: dict | None = None, sess=None) -> dict:
    """Pull every configured district; refresh the manifest and the error log."""
    cfg = cfg or config.load_sources_config()
    sess = sess or session()
    reqs = requests_for(cfg)
    manifest: dict = {}
    errors: list[dict] = []
    log(f"fetching parcel uses for {len(reqs)} water district(s) from DWR REST")
    for req in reqs:
        try:
            n = fetch_request(sess, req, manifest, cfg)
        except LimitReached as err:
            errors.append({"source": REST, "name": req.name, "error": str(err), "at": _now()})
            log(f"  ✗ {req.name}: {err}; stopping")
            break
        except Exception as err:  # noqa: BLE001  (durable, not fatal)
            errors.append({"source": REST, "name": req.name,
                           "error": f"{type(err).__name__}: {err}", "at": _now()})
            log(f"  ✗ {req.name}: {type(err).__name__}: {err}")
            continue
        log(f"  ✓ {req.name} ({req.purpose}): {n:,} rows")
    write_manifest(manifest)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / "fetch_errors_rest.json").write_text(json.dumps(errors, indent=2) + "\n")
    return manifest


def seed_demo(fixtures: Path, cfg: dict | None = None) -> dict:
    """Offline demo: copy the trimmed real pages in ``fixtures/<purpose>/`` into the raw
    tree and record every other configured district as empty (as a 404 would)."""
    cfg = cfg or config.load_sources_config()
    manifest: dict = {}
    for req in requests_for(cfg):
        page, src = 1, fixtures / req.purpose / f"{req.name}_p1.json"
        url = page_url(req, page, cfg)
        if not src.exists():
            _record(manifest, req, page, None, 0, url, cfg)
            continue
        doc = minimize(check_payload(src.read_bytes()), fields(cfg))
        path = req.page_path(page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
        _record(manifest, req, page, path, len(doc["ResultList"]), url, cfg)
    write_manifest(manifest)
    return manifest


def load(purpose: str = "publish", cfg: dict | None = None) -> pd.DataFrame:
    """The raw rows of every district pulled for ``purpose``, with district and division.

    Raises :class:`MissingDistricts` if a configured district has no manifest entry.
    """
    cfg = cfg or config.load_sources_config()
    manifest = read_manifest()
    wanted = [r for r in requests_for(cfg) if r.purpose == purpose]
    have = {(m["purpose"], m["water_district"]) for m in manifest.values()}
    missing = [r.name for r in wanted if (purpose, r.water_district) not in have]
    if missing:
        raise MissingDistricts(f"no {purpose} pull recorded for {', '.join(missing)}")
    frames = []
    for m in sorted(manifest.values(), key=lambda m: (m["water_district"], m["page"])):
        if m["purpose"] != purpose or not m["file"]:
            continue
        doc = check_payload((config.PARCEL_USES_DIR / purpose / m["file"]).read_bytes())
        df = pd.DataFrame(doc["ResultList"], columns=fields(cfg))
        frames.append(df.assign(water_district=m["water_district"], division=m["division"]))
    if not frames:
        return pd.DataFrame(columns=[*fields(cfg), "water_district", "division"])
    return pd.concat(frames, ignore_index=True)


def without_acres(raw: pd.DataFrame) -> pd.DataFrame:
    """The raw REST rows DWR serves with no ``acresProrated``. ``build_parcel_uses`` leaves
    them out (``acres_prorated`` is never null in the table) and the audit names them; the
    first was a Water District 61 parcel modified on 2026-12-15 (#247)."""
    return raw[pd.to_numeric(raw["acresProrated"], errors="coerce").isna()]


def build_parcel_uses(raw: pd.DataFrame, run_id: str) -> pd.DataFrame:
    """Raw REST rows -> the ``parcel_uses`` table (snake_case, stable types). Rows with no
    acres are left out (see :func:`without_acres`); any other null still fails validation."""
    raw = raw.drop(index=without_acres(raw).index)
    df = raw.rename(columns=schema.PARCEL_USE_RENAME).assign(run_id=run_id)
    df = schema.coerce(df.reindex(columns=schema.COLUMNS["parcel_uses"]))
    for col in ("acres_prorated", "acres_total"):
        df[col] = df[col].round(4)
    return df.sort_values(schema.PARCEL_USES_SORT, kind="stable").reset_index(drop=True)


def build_acres(uses: pd.DataFrame, run_id: str) -> pd.DataFrame:
    """Prorated acres and rows by division, water district, year, crop and method."""
    key = schema.KEYS["parcel_use_acres"]
    g = (uses.groupby(key, dropna=False, sort=True)
         .agg(rows=("acres_prorated", "size"), acres_prorated=("acres_prorated", "sum"))
         .reset_index())
    g["acres_prorated"] = g["acres_prorated"].round(2)
    div = reference.load("waterdivision")[["division", "divisionName"]]
    wd = reference.load("waterdistrict")[["waterDistrict", "waterDistrictName"]]
    for frame, col in ((div, "division"), (wd, "waterDistrict")):
        frame[col] = pd.to_numeric(frame[col], errors="coerce").astype("Int64")
    g = (g.merge(div.rename(columns={"divisionName": "division_name"}), on="division",
                 how="left")
          .merge(wd.rename(columns={"waterDistrict": "water_district",
                                    "waterDistrictName": "water_district_name"}),
                 on="water_district", how="left"))
    g = schema.coerce(g.assign(run_id=run_id).reindex(columns=schema.COLUMNS["parcel_use_acres"]))
    return g.sort_values(key, kind="stable", na_position="last").reset_index(drop=True)


#: A parcel-ditch row agrees when both acreages differ by at most this share.
CROSSCHECK_TOLERANCE = 0.001


def _close(a: pd.Series, b: pd.Series) -> pd.Series:
    a, b = a.astype(float), b.astype(float)
    return (a - b).abs() <= CROSSCHECK_TOLERANCE * b.abs().clip(lower=1.0)


def _gis_rows(parcels: pd.DataFrame, districts: set[str]) -> pd.DataFrame:
    """One row per geodatabase parcel per ditch WDID in ``districts``, with its acres
    and its acres split evenly over all of its ditches."""
    if "source_cal_year" not in parcels:
        parcels = parcels.assign(source_cal_year=parcels["cal_year"])
    p = parcels[["cal_year", "source_cal_year", "parcel_id", "acres", "sw_wdids"]].copy()
    p = p[p["sw_wdids"].fillna("") != ""]
    p["wdid"] = p["sw_wdids"].str.split(schema.LIST_SEP)
    p["n_sw"] = p["wdid"].str.len()
    p = p.explode("wdid")
    p["prorated"] = p["acres"].astype(float) / p["n_sw"]
    p = p[p["wdid"].str[:2].isin(districts)]
    return p.assign(cal_year=pd.to_numeric(p["cal_year"]).astype("Int64"),
                    source_cal_year=pd.to_numeric(p["source_cal_year"]).astype("Int64"),
                    parcel_id=pd.to_numeric(p["parcel_id"]).astype("Int64"))[
        ["wdid", "cal_year", "source_cal_year", "parcel_id", "acres", "prorated"]]


def crosscheck(parcels: pd.DataFrame, rest_raw: pd.DataFrame) -> dict:
    """Match REST rows with the geodatabase parcels, parcel by parcel (#193).

    Each geodatabase parcel becomes one row per ditch WDID (``sw_wdids``), with its
    acres and its acres split evenly over those ditches. Rows are matched on
    ``(wdid, cal_year, parcel_id)``; a matched row agrees when REST ``acresTotal``
    equals the parcel's acres and ``acresProrated`` the prorated acres. Only ditches
    of the REST rows' water districts are compared (by the WDID's district, so a
    parcel in a neighboring district served by one of their ditches is included),
    and only years both sides map: a year only one side has (REST maps 2025 in
    Divisions 4-7, their geodatabases stop at 2023) is listed, not counted as a
    mismatch.

    REST ``calYear`` 0 is not a year. It matches geodatabase parcels whose
    ``CAL_YEAR`` attribute is 0 (227 parcels of Division 5's 2023 layer, 2026-12-16),
    so those rows are matched separately on ``(wdid, parcel_id)`` against parcels
    whose ``source_cal_year`` is 0 (``rest_cal_year_0_matched``).
    """
    if rest_raw.empty or parcels.empty:
        return {"compared": 0}
    districts = {f"{int(w):02d}" for w in rest_raw["water_district"].unique()}
    gis = _gis_rows(parcels, districts)
    rest = pd.DataFrame({
        "wdid": rest_raw["wdid"].astype(str),
        "cal_year": pd.to_numeric(rest_raw["calYear"]).astype("Int64"),
        "parcel_id": pd.to_numeric(rest_raw["parcelId"]).astype("Int64"),
        "rest_total": pd.to_numeric(rest_raw["acresTotal"]),
        "rest_prorated": pd.to_numeric(rest_raw["acresProrated"])})
    undated = rest[rest["cal_year"] == 0]
    rest = rest[rest["cal_year"] != 0]
    gis_years = set(gis["cal_year"].dropna().astype(int))
    rest_years = set(rest["cal_year"].dropna().astype(int))
    years = gis_years & rest_years
    gis_y = gis[gis["cal_year"].isin(years)].drop(columns="source_cal_year")
    rest_y = rest[rest["cal_year"].isin(years)]
    key = ["wdid", "cal_year", "parcel_id"]
    m = gis_y.merge(rest_y, on=key, how="outer", indicator=True)
    both = m[m["_merge"] == "both"].copy()
    both["agrees"] = (_close(both["rest_total"], both["acres"])
                      & _close(both["rest_prorated"], both["prorated"]))
    both["diff"] = (both["rest_total"] - both["acres"].astype(float)).abs()
    worst = both[~both["agrees"]].sort_values("diff", ascending=False).head(5)
    zero = gis[gis["source_cal_year"] == 0].drop_duplicates(["wdid", "parcel_id"])
    zm = undated.merge(zero[["wdid", "parcel_id", "cal_year", "acres"]],
                       on=["wdid", "parcel_id"], how="inner", suffixes=("", "_gis"))
    zm = zm[_close(zm["rest_total"], zm["acres"])]
    return {
        "districts": sorted(districts),
        "years": sorted(years),
        "years_only_in_gis": sorted(gis_years - rest_years),
        "years_only_in_rest": sorted(rest_years - gis_years),
        "compared": len(both),
        "agree": int(both["agrees"].sum()),
        "only_in_gis": int((m["_merge"] == "left_only").sum()),
        "only_in_rest": int((m["_merge"] == "right_only").sum()),
        "rest_without_parcel_id": int(rest["parcel_id"].isna().sum()),
        "rest_cal_year_0": len(undated),
        "rest_cal_year_0_matched": len(zm),
        "rest_cal_year_0_layer_years": sorted(int(y) for y in zm["cal_year_gis"].unique()),
        "gis_acres": round(float(both["prorated"].sum()), 1),
        "rest_acres": round(float(both["rest_prorated"].sum()), 1),
        "worst": [{"wdid": w, "cal_year": int(y), "parcel_id": int(i),
                   "gis_acres": round(float(g), 3), "rest_acres": round(float(a), 3)}
                  for w, y, i, g, a in zip(worst["wdid"], worst["cal_year"],
                                           worst["parcel_id"], worst["acres"],
                                           worst["rest_total"], strict=True)],
    }


def crosscheck_divisions(parcels: pd.DataFrame, rest_raw: pd.DataFrame) -> dict[int, dict]:
    """:func:`crosscheck` per division of the published REST rows (#161): Divisions
    4-7 against their geodatabases, District 47 inside Division 6."""
    if rest_raw.empty:
        return {}
    return {int(d): crosscheck(parcels, g)
            for d, g in rest_raw.groupby("division", sort=True)}
