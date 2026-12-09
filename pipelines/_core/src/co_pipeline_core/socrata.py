"""Socrata SODA reads from data.colorado.gov (issues #101, #102).

A few State datasets exist only on the Colorado Information Marketplace
(data.colorado.gov): the dam-safety active design review, SWSI, substitute water
supply plans. This module is the shared way to read them:

- :func:`resource_url` builds one page of a SODA 2.x request with an explicit
  ``$select=`` (GOVERNANCE.md §Personal information, rule 1: personal columns never
  reach ``data/original/``), a stable ``$order`` and ``$limit``/``$offset`` paging.
  The column list passes through :func:`co_pipeline_core.personal_info.check_fields`
  with ``socrata=True``, so a dropped column can't be requested in any spelling.
- :func:`fetch_rows` pages until a short page and returns every row.
- :func:`dataset_metadata` reads ``/api/views/<id>.json`` and returns only the fields
  provenance needs (name, ``rowsUpdatedAt`` as ISO-8601 UTC, license). It never
  returns the attribution link: one State dataset's attribution links a staff
  member's personal profile (GOVERNANCE.md rule 5), so the pipelines attribute to
  the agency and the dataset page instead.

No app token is sent: light, paged use of public datasets doesn't need one.
"""
from __future__ import annotations

import datetime as _dt
from urllib.parse import urlencode

from co_pipeline_core import fetch as _fetch
from co_pipeline_core import personal_info

DOMAIN = "data.colorado.gov"
#: SODA 2.x accepts up to 50,000 rows per page.
PAGE_SIZE = 50_000


def dataset_page(dataset_id: str, domain: str = DOMAIN) -> str:
    """The human-facing page of a dataset (what a citation should link)."""
    return f"https://{domain}/d/{dataset_id}"


def resource_url(dataset_id: str, select: list[str], *, domain: str = DOMAIN,
                 order: str = ":id", limit: int = PAGE_SIZE, offset: int = 0,
                 mixed: bool = False, where: str = "") -> str:
    """One page of ``https://<domain>/resource/<id>.json`` with the named columns only.

    ``mixed=True`` is for datasets whose rows are not wells (dams, plans): the
    precise-location columns (``utm_x``, ``section``, ``q40``) are then allowed.
    """
    cols = personal_info.check_fields(select, socrata=True, mixed=mixed)
    q = {"$select": ",".join(cols), "$order": order, "$limit": limit, "$offset": offset}
    if where:
        q["$where"] = where
    return f"https://{domain}/resource/{dataset_id}.json?{urlencode(q, safe=',:$')}"


def fetch_rows(sess, dataset_id: str, select: list[str], *, domain: str = DOMAIN,
               order: str = ":id", page_size: int = PAGE_SIZE, mixed: bool = False,
               where: str = "", max_retries: int = 4, timeout: int = 120) -> tuple[list[dict], list[str]]:
    """Every row of a dataset, paged. Returns ``(rows, urls requested)``.

    Raises ``RuntimeError`` on an HTTP error and ``ValueError`` if a page is not a
    JSON list or carries a column that was not selected.
    """
    rows: list[dict] = []
    urls: list[str] = []
    wanted = set(select)
    offset = 0
    while True:
        url = resource_url(dataset_id, select, domain=domain, order=order, limit=page_size,
                           offset=offset, mixed=mixed, where=where)
        urls.append(url)
        resp = _fetch.get_with_retry(sess, url, max_retries=max_retries, timeout=timeout,
                                     retry_codes=(429, 502, 503))
        if resp.status_code != 200:
            raise RuntimeError(f"{dataset_id}: HTTP {resp.status_code} for {url}")
        page = resp.json()
        if not isinstance(page, list):
            raise ValueError(  # noqa: TRY004  (bad data, not a caller error)
                f"{dataset_id}: expected a JSON list, got {str(page)[:120]!r}")
        extra = sorted({k for r in page for k in r} - wanted)
        if extra:
            raise ValueError(f"{dataset_id}: unselected column(s) in response: {extra}")
        rows.extend(page)
        if len(page) < page_size:
            return rows, urls
        offset += page_size


def epoch_to_iso(epoch) -> str:
    """Socrata's epoch seconds (``rowsUpdatedAt``) -> ``YYYY-MM-DDTHH:MM:SSZ`` ('' if unset)."""
    if epoch in (None, ""):
        return ""
    return _dt.datetime.fromtimestamp(int(epoch), _dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def metadata_fields(view: dict) -> dict:
    """The provenance fields of a ``/api/views/<id>.json`` document, nothing else."""
    lic = view.get("license") or {}
    return {"id": view.get("id", ""), "name": view.get("name", ""),
            "rows_updated_at": epoch_to_iso(view.get("rowsUpdatedAt")),
            "license": lic.get("name", "") if isinstance(lic, dict) else str(lic),
            "license_id": view.get("licenseId", "") or ""}


def dataset_metadata(sess, dataset_id: str, *, domain: str = DOMAIN, max_retries: int = 4,
                     timeout: int = 60) -> dict:
    """Name, last row update and license of a dataset (see :func:`metadata_fields`)."""
    url = f"https://{domain}/api/views/{dataset_id}.json"
    resp = _fetch.get_with_retry(sess, url, max_retries=max_retries, timeout=timeout,
                                 retry_codes=(429, 502, 503))
    if resp.status_code != 200:
        raise RuntimeError(f"{dataset_id}: HTTP {resp.status_code} for {url}")
    return metadata_fields(resp.json())
