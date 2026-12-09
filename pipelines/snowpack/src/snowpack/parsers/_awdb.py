"""Shared parser for NRCS AWDB ``data`` responses (SNOTEL + snow course).

The AWDB REST ``data`` endpoint returns (confirmed against the live API)::

    [{"stationTriplet": "713:CO:SNTL",
      "data": [
        {"stationElement": {"elementCode": "WTEQ", "storedUnitCode": "in",
                            "beginDate": "1979-10-01 00:00", ...},
         "values": [{"date": "2024-03-01", "value": 16.0,
                     "qcFlag": "V", "qaFlag": "P"}, ...]},
        {"stationElement": {"elementCode": "SNWD", ...}, "values": [...]},
        ...]}]

Snow courses use the SAME shape but each value is
``{"month", "monthPart", "year", "collectionDate", "value", ...}`` — the
measurement date is ``collectionDate``, not ``date`` (the ``date_field`` argument
selects it). ``collectionDate`` is sometimes blank or wrong, so snow-course values
are dated per survey by :mod:`snowpack.survey_dates` (#222): a missing date, a date
more than 45 days from the survey period, or two surveys on one day → the period's
date, with NRCS's date kept in ``collection_date_reported`` and the reason in
``qa_flag``. One response carries a station's FULL period of record across all
requested elements.

Cleaning at parse time:

- **Element → canonical variable** via :data:`ELEMENT_MAP`; unknown elements are
  skipped (never crash on an unexpected code).
- **Impossible negatives → NA.** SWE, snow depth, and precipitation accumulation
  cannot be negative; AWDB's missing sentinels (e.g. ``-99.9``) and any stray
  negative are mapped to NA, never silently kept or zero-filled.
- **Flags preserved.** ``qcFlag`` (quality control) and ``qaFlag`` (approval) are
  space-joined into ``qa_flag`` so the *reason* a value is what it is survives; a
  snow-course date repair appends its ``dated_by_period:<reason>`` token.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from snowpack import schema, survey_dates
from snowpack.sources import Artifact

# AWDB element code → (canonical variable, concept key).
ELEMENT_MAP = {
    "WTEQ": ("swe_in", "snowpack.swe_in"),
    "SNWD": ("snow_depth_in", "snowpack.snow_depth_in"),
    "PREC": ("precip_accum_in", "snowpack.precip_accum_in"),
    # Declared for extensibility — not requested in this build, mapped defensively.
    "SNDN": ("snow_density_pct", "snowpack.snow_density_pct"),
    "TOBS": ("air_temp_obs_f", "snowpack.air_temp_obs_f"),
}


def _flag(v: dict) -> str:
    return " ".join(
        str(v.get(k)).strip() for k in ("qcFlag", "qaFlag")
        if v.get(k) not in (None, "", "None")
    ).strip()


def _value(raw) -> float | None:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    # Impossible negatives (missing sentinels) → NA. SWE / depth /
    # precip-accumulation are non-negative physical quantities.
    return None if val < 0 else val


def _parse(path: Path, artifact: Artifact, *, source: str,
           date_field: str) -> tuple[pd.DataFrame, list[dict]]:
    """Parse one response → ``(canonical frame, survey-date audit rows)``."""
    payload = json.loads(Path(path).read_text())
    if not isinstance(payload, list):  # defensive: an error body or sentinel
        return schema.normalize_long(pd.DataFrame(columns=schema.LONG_COLUMNS)), []

    by_survey = date_field == "collectionDate"  # snow courses: date per survey (#222)
    records, report = [], []
    for station in payload:
        if not isinstance(station, dict):
            continue
        site_id = station.get("stationTriplet") or artifact.metadata.get("site_id")
        site_name = artifact.metadata.get("site_name")
        kept = []  # (variable, concept, raw value dict, parsed value)
        for block in station.get("data", []) or []:
            se = block.get("stationElement", {}) or {}
            code = se.get("elementCode")
            mapped = ELEMENT_MAP.get(code)
            if not mapped:
                continue  # element we didn't ask for / don't model — skip, don't crash
            variable, concept = mapped
            for v in block.get("values", []) or []:
                val = _value(v.get("value"))
                if by_survey:
                    # A placeholder with neither a value nor a date carries nothing.
                    if v.get("value") is None and not v.get("collectionDate"):
                        continue
                elif not (v.get(date_field) or v.get("date")):
                    continue
                kept.append((variable, concept, v, val))

        surveys = None
        if by_survey:
            pairs = [(var, v) for var, _c, v, _val in kept]
            surveys, unresolved = survey_dates.date_surveys(pairs)
            report += survey_dates.report_rows(
                [(var, v, val) for var, _c, v, val in kept], surveys, unresolved,
                source=source, site_id=site_id, site_name=site_name)

        for variable, concept, v, val in kept:
            flag = _flag(v)
            reported = pd.NA
            if surveys is not None:
                s = surveys[(v.get("year"), v.get("month"), str(v.get("monthPart")))]
                if s.date is None:
                    continue  # no collectionDate and no usable period: listed as undatable
                when = s.date.strftime("%Y-%m-%d")
                if s.reason is not None:
                    flag = " ".join(x for x in (flag, survey_dates.REASON_FLAGS[s.reason]) if x)
                    if s.reported is not None:
                        reported = s.reported.strftime("%Y-%m-%d")
            else:
                when = v.get(date_field) or v.get("date")
            records.append({
                "source": source,
                "vintage": artifact.vintage,
                "site_id": site_id,
                "site_name": site_name,
                "datetime": when,
                "variable": variable,
                "value": val,
                "unit": schema.VARIABLES.get(variable),
                "qa_flag": flag or pd.NA,
                "concept": concept,
                "collection_date_reported": reported,
            })
    df = pd.DataFrame.from_records(records, columns=schema.LONG_COLUMNS)
    return schema.normalize_long(df), report


def parse_awdb(path: Path, artifact: Artifact, *, source: str, date_field: str) -> pd.DataFrame:
    """Parse one saved AWDB ``data`` response into the canonical tidy-long frame.

    ``source`` pins the registry slug (``nrcs_snotel`` / ``nrcs_snowcourse``);
    ``date_field`` is ``"date"`` for SNOTEL daily values, ``"collectionDate"`` for
    snow-course semimonthly values (dated per survey, see :mod:`snowpack.survey_dates`).
    """
    return _parse(path, artifact, source=source, date_field=date_field)[0]


def survey_date_report(path: Path, artifact: Artifact, *, source: str) -> list[dict]:
    """The survey-date audit rows (repairs, unresolved collisions, undatable values)
    for one saved snow-course response; see :func:`snowpack.survey_dates.report_rows`."""
    return _parse(path, artifact, source=source, date_field="collectionDate")[1]
