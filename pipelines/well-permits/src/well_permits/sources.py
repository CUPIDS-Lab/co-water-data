"""The two sources and the person-free column lists they are fetched with.

Every request names its columns (``fields=`` on DWR REST, ``$select=`` on Socrata),
so owner, contact, address and parcel columns never reach ``data/original/``, the
requests cache or the audit (``GOVERNANCE.md`` §Personal information in public
agency records, rule 1). Each list below is wrapped in
``personal_info.check_fields``, so importing this module fails if someone adds a
dropped column.

- ``dwr_wellpermit`` — DWR REST ``wellpermits/wellpermit``: one row per permit or
  application location (about 655,000). Partitioned by the first character of the
  receipt number (``receipt=0*``, ``1*``, ...), 50,000 rows a page: a query by water
  division would miss the 2,700-odd records that have no division.
- ``gwc_final_permits`` — Colorado Ground Water Commission final permits for
  designated-basin wells (Socrata ``4rcf-bncv``, about 7,050 rows; not on REST).

Rows are not stamped with coordinates here; :mod:`well_permits.clean` rounds them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

from co_pipeline_core import personal_info

from well_permits import config

#: DWR REST ``wellpermits/wellpermit`` columns we fetch. Left out: every
#: ``contact*`` / ``physical*`` column, ``parcelName``, and the precise-location
#: columns (``section``, ``q160``/``q40``/``q10``, ``coordsNs``/``coordsEw`` and
#: their directions, ``utmX``/``utmY``). Latitude and longitude are fetched and
#: rounded to 0.01 degree in ``clean`` before anything is published.
WELLPERMIT_FIELDS: list[str] = personal_info.check_fields([
    "receipt", "permit", "permitCurrentStatusDescr", "permitCategoryDescr",
    "division", "waterDistrict", "county", "designatedBasinName",
    "managementDistrictName", "denverBasinAquifer",
    "locationType", "pm", "township", "range", "latitude", "longitude",
    "locationAccuracy",
    "dateApplicationReceived", "datePermitIssued", "datePermitExpires",
    "dateWellCompleted", "datePumpInstalled", "date1stBeneficialUse", "dateWellPlugged",
    "associatedAquifers", "asBuiltAquifers", "associatedUses",
    "elevation", "depthTotal", "topPerforatedCasing", "bottomPerforatedCasing",
    "pumpTestYield", "staticWaterLevel", "staticWaterLevelDate",
    "wdid", "associatedCaseNumbers",
    "driller", "drillerLic", "pumpInstaller", "pumpLic",
    "modified", "moreInformation",
])

#: Socrata ``4rcf-bncv`` columns we select. Left out: ``claimant`` (the owner),
#: ``section``, ``q160``/``q40``/``q10``, ``coordsew``/``coordsns`` and directions,
#: ``utm_x``/``utm_y``, the ``location`` point, and the free-text ``comment``.
FINAL_PERMIT_SELECT: list[str] = personal_info.check_fields([
    "permit_no", "permit_suf", "status", "designated_basin", "management_district",
    "date_issued", "date_amended", "div", "wd", "county", "pm", "township", "range",
    "location_accuracy", "priority_date", "appropriation", "pump_rate", "flow_meter",
    "acres", "use1", "use2", "special_use", "aquifer1", "aquifer2", "aquifer_other",
    "commingled_authorization", "commingled_wells", "commingled_approp",
    "commingled_acres", "altpt_authorization", "altpt_wells", "expacres_authorized",
    "expacres_priority", "expacres_acres", "expacres_approp", "more_information",
], socrata=True)

#: Licenses recorded in ``provenance.csv``.
LICENSES = {
    "dwr_wellpermit": "Public / 'as-is' (Colorado DWR; State of Colorado Terms of Service)",
    "gwc_final_permits": "Public Domain (data.colorado.gov; State of Colorado Terms of Service)",
}


@dataclass
class Artifact:
    """One downloadable unit: one API response saved under ``data/original/``."""

    source: str
    vintage: str
    url: str
    local_path: Path
    metadata: dict = field(default_factory=dict)


def rest_url(source: str, *, prefix: str | None = None, division: int | None = None,
             page_index: int = 1, page_size: int | None = None,
             fields: list[str] | None = None) -> str:
    """A DWR REST URL for one page of the receipts starting with ``prefix`` (the
    snapshot) or of one water ``division`` (the count check). DWR's ``PageCount`` is
    the number of ``pageSize`` pages. No API key in the URL: the shared session sends
    it in the ``Token`` header."""
    cfg = config.load_sources_config()[source]
    if (prefix is None) == (division is None):
        raise ValueError("give exactly one of prefix= or division=")
    q = {"format": "json"}
    q.update({"receipt": f"{prefix}*"} if prefix is not None else {"division": division})
    q.update({"pageSize": page_size or cfg["page_size"], "pageIndex": page_index,
              "fields": ",".join(personal_info.check_fields(fields or WELLPERMIT_FIELDS))})
    return f"{cfg['base_url'].rstrip('/')}/{cfg['endpoint']}?{urlencode(q)}"


def count_url(division: int) -> str:
    """The cheapest REST call that reports a division's permit count: one row of one
    column; the response's ``PageCount`` is then the row count."""
    return rest_url("dwr_wellpermit", division=division, page_size=1, fields=["receipt"])


def socrata_url(source: str, *, offset: int = 0) -> str:
    cfg = config.load_sources_config()[source]
    q = {"$select": ",".join(FINAL_PERMIT_SELECT), "$order": "permit_no,permit_suf",
         "$limit": cfg["page_size"], "$offset": offset}
    return f"{cfg['base_url'].rstrip('/')}/{cfg['dataset']}.json?{urlencode(q)}"


def socrata_count_url() -> str:
    """Per-division row counts of the Socrata well-permit mirror ``wumm-7awb``: an
    aggregate query, so no permit rows (and no personal columns) are fetched."""
    cfg = config.load_sources_config()["socrata_wellpermit_mirror"]
    q = {"$select": "div,count(*)", "$group": "div", "$order": "div"}
    return f"{cfg['base_url'].rstrip('/')}/{cfg['dataset']}.json?{urlencode(q)}"


def page_path(source: str, vintage: str, prefix: str, page_index: int) -> Path:
    return config.ORIGINAL / source / vintage / f"receipt-{prefix}_p{page_index:03d}.json"


def discover(vintage: str, *, sources: list[str] | None = None,
             prefixes: str | None = None) -> list[Artifact]:
    """First-page artifacts for the REST receipt prefixes (``fetch`` walks the
    remaining pages) and the single Socrata artifact. Cheap: builds URLs, no I/O."""
    cfg = config.load_sources_config()
    arts: list[Artifact] = []
    src = "dwr_wellpermit"
    if not sources or src in sources:
        for prefix in prefixes or cfg[src]["receipt_prefixes"]:
            arts.append(Artifact(src, vintage, rest_url(src, prefix=prefix),
                                 page_path(src, vintage, prefix, 1),
                                 {"prefix": prefix, "page_index": 1}))
    if not sources or "gwc_final_permits" in sources:
        arts.append(Artifact("gwc_final_permits", vintage, socrata_url("gwc_final_permits"),
                             config.ORIGINAL / "gwc_final_permits" / vintage / "p001.json",
                             {"page_index": 1}))
    return arts
