"""Snow-course survey dates: when ``collectionDate`` cannot be used, date from the period (#222).

AWDB gives every snow-course value its **reporting period** (``year``, ``month``,
``monthPart``) and, separately, the **collectionDate** a surveyor entered. Most
collection dates sit within a few days of the period, but some are blank and some
are months or a year off (Lake Irene's 1986 May survey is dated 1985-09-01), and a
few surveys of one station share a date. Dating by ``collectionDate`` alone lost
or misdated those values. This module decides one date per **survey** (one
station's values for one period, SWE and depth together) by the maintainer rule of
2026-12-09 ("date from period"):

1. **Period date.** AWDB's semimonthly periods are halves of a month, and a
   survey is filed in the half that *ends* on its nominal date: ``monthPart`` ``"2"``
   of month *M* is the first-of-month survey of *M + 1* (the "Feb 1" survey is
   ``month=1, monthPart="2"``, collected about Jan 25 – Feb 4), and ``monthPart``
   ``"1"`` of *M* is the mid-month survey of *M* (``month=5, monthPart="1"`` is the
   "May 15" survey). ``year`` is the calendar year of ``month``, so
   ``(Y, 12, "2")`` is the Jan 1 survey of *Y + 1*.
2. **The survey's collectionDate** is the one its values carry. NRCS repeats it on
   each element; where one element leaves it blank and the other has it, the survey
   uses the one it has.
3. **Missing:** no collectionDate → the period date (flag ``dated_by_period:missing``).
4. **Far:** collectionDate more than :data:`MAX_DAYS_FROM_PERIOD` (45) days from the
   period date → the period date (flag ``dated_by_period:far``). In the 2026-12-09
   build no correct date was more than 37 days off and no wrong one less than 60.
5. **Collision:** two or more surveys of one station on the same day (sharing a
   variable) would collapse to one row. Every colliding survey whose date is not
   already its period date is moved to its period date (flag
   ``dated_by_period:collision``), repeated until nothing collides. Each period has
   its own period date, so this leaves no collision unless AWDB serves one period
   twice; such a value is kept as the parser always did (the later one wins) and
   listed as ``collision_unresolved``.

Nothing is dropped silently: every repaired value and every unresolved collision
is written to ``data/audit/survey_date_repairs.csv`` (:func:`write_report`) and
counted in the run summary (:func:`summary_markdown`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

MAX_DAYS_FROM_PERIOD = 45

FLAG_MISSING = "dated_by_period:missing"
FLAG_FAR = "dated_by_period:far"
FLAG_COLLISION = "dated_by_period:collision"
REASON_FLAGS = {"missing": FLAG_MISSING, "far": FLAG_FAR, "collision": FLAG_COLLISION}
#: Audit-only outcomes (no repair possible): two values left on one key, or no date at all.
UNRESOLVED = "collision_unresolved"
UNDATABLE = "undatable"

REPORT_CSV = "survey_date_repairs.csv"
SUMMARY_JSON = "survey_date_repairs.json"
REPORT_COLUMNS = ["source", "site_id", "site_name", "year", "month", "month_part",
                  "period_date", "collection_date_reported", "days_from_period",
                  "datetime", "variable", "value", "repair"]


def period_date(year, month, month_part) -> pd.Timestamp | None:
    """The nominal survey date of an AWDB semimonthly period (see module docs), or
    ``None`` when the period is incomplete or not a half-month part."""
    try:
        y, m, part = int(year), int(month), str(month_part).strip()
    except (TypeError, ValueError):
        return None
    if not 1 <= m <= 12:
        return None
    if part == "1":
        return pd.Timestamp(y, m, 15)
    if part == "2":
        return pd.Timestamp(y + 1, 1, 1) if m == 12 else pd.Timestamp(y, m + 1, 1)
    return None


def _day(text) -> pd.Timestamp | None:
    if text in (None, "", "None"):
        return None
    ts = pd.to_datetime(str(text)[:10], errors="coerce")
    return None if pd.isna(ts) else ts


@dataclass
class Survey:
    """One station's values for one period, and the date decided for them."""
    period: tuple
    period_date: pd.Timestamp | None
    reported: pd.Timestamp | None       # the survey's collectionDate (day), if any
    variables: set
    date: pd.Timestamp | None = None    # the date published
    reason: str | None = None           # missing | far | collision | None (used as-is)

    @property
    def days_from_period(self) -> int | None:
        if self.reported is None or self.period_date is None:
            return None
        return int((self.reported - self.period_date).days)


def date_surveys(values: list[tuple[str, dict]]) -> tuple[dict, list[tuple]]:
    """Decide the date of every survey of ONE station.

    ``values`` are ``(variable, raw AWDB value dict)`` pairs for the values the
    parser keeps. Returns ``(surveys, unresolved)``: ``surveys`` maps the period key
    ``(year, month, monthPart)`` to its :class:`Survey`; ``unresolved`` lists the
    ``(variable, date)`` keys still held by more than one value.
    """
    reported: dict[tuple, list] = {}
    variables: dict[tuple, set] = {}
    for variable, v in values:
        key = (v.get("year"), v.get("month"), str(v.get("monthPart")))
        reported.setdefault(key, [])
        day = _day(v.get("collectionDate"))
        if day is not None:
            reported[key].append(day)
        variables.setdefault(key, set()).add(variable)

    surveys = {}
    for key, days in reported.items():
        # NRCS repeats one collectionDate per survey; were two ever to differ, the
        # earliest is taken (none did in the 2026-12-09 build).
        rep = min(days) if days else None
        s = Survey(key, period_date(*key), rep, variables[key])
        if rep is None:
            s.date, s.reason = s.period_date, "missing"
        elif s.period_date is not None and abs(s.days_from_period) > MAX_DAYS_FROM_PERIOD:
            s.date, s.reason = s.period_date, "far"
        else:
            s.date = rep
        surveys[key] = s

    while True:
        moved = False
        for group in _collisions(surveys.values()):
            for s in group:
                if s.reason is None and s.period_date is not None and s.date != s.period_date:
                    s.date, s.reason = s.period_date, "collision"
                    moved = True
        if not moved:
            break

    unresolved = [(var, day) for (var, day), n in _key_counts(values, surveys).items() if n > 1]
    return surveys, unresolved


def _collisions(surveys) -> list[list[Survey]]:
    by_key: dict[tuple, list] = {}
    for s in surveys:
        if s.date is None:
            continue
        for var in s.variables:
            by_key.setdefault((var, s.date), []).append(s)
    return [g for g in by_key.values() if len(g) > 1]


def _key_counts(values, surveys) -> dict:
    counts: dict[tuple, int] = {}
    for variable, v in values:
        s = surveys[(v.get("year"), v.get("month"), str(v.get("monthPart")))]
        if s.date is not None:
            counts[(variable, s.date)] = counts.get((variable, s.date), 0) + 1
    return counts


def report_rows(values: list[tuple[str, dict, float | None]], surveys: dict,
                unresolved: list[tuple], *, source: str, site_id: str,
                site_name: str | None) -> list[dict]:
    """Audit rows for one station: every repaired value, every value left on a key
    it shares (``collision_unresolved``) and every value with no date at all
    (``undatable``, not published). ``values`` are ``(variable, raw value dict,
    published value)``."""
    rows = []
    clash = set(unresolved)
    for variable, v, value in values:
        s = surveys[(v.get("year"), v.get("month"), str(v.get("monthPart")))]
        if s.date is None:
            repair = UNDATABLE
        elif (variable, s.date) in clash:
            repair = UNRESOLVED
        elif s.reason is not None:
            repair = REASON_FLAGS[s.reason]
        else:
            continue
        rows.append({
            "source": source, "site_id": site_id, "site_name": site_name,
            "year": v.get("year"), "month": v.get("month"), "month_part": v.get("monthPart"),
            "period_date": _fmt(s.period_date), "collection_date_reported": _fmt(s.reported),
            "days_from_period": s.days_from_period, "datetime": _fmt(s.date),
            "variable": variable, "value": value, "repair": repair,
        })
    return rows


def _fmt(ts) -> str | None:
    return None if ts is None else ts.strftime("%Y-%m-%d")


def write_report(rows: pd.DataFrame, audit_dir: Path) -> dict:
    """Write ``survey_date_repairs.csv`` (one row per value) and a JSON summary of
    the counts; return the summary."""
    audit_dir = Path(audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    rows = rows.reindex(columns=REPORT_COLUMNS)
    rows.to_csv(audit_dir / REPORT_CSV, index=False)
    by_repair = rows["repair"].value_counts().to_dict() if len(rows) else {}
    surveys = (rows.drop_duplicates(["site_id", "year", "month", "month_part"])["repair"]
               .value_counts().to_dict() if len(rows) else {})
    summary = {
        "max_days_from_period": MAX_DAYS_FROM_PERIOD,
        "values": len(rows),
        "values_by_repair": {k: int(n) for k, n in by_repair.items()},
        "surveys_by_repair": {k: int(n) for k, n in surveys.items()},
        "stations": int(rows["site_id"].nunique()) if len(rows) else 0,
    }
    (audit_dir / SUMMARY_JSON).write_text(json.dumps(summary, indent=2))
    return summary


def read_summary(audit_dir: Path) -> dict | None:
    """The counts :func:`write_report` saved, or ``None`` if no report was written."""
    path = Path(audit_dir) / SUMMARY_JSON
    return json.loads(path.read_text()) if path.exists() else None


def summary_markdown(audit_dir: Path) -> str:
    """The repair counts as a Markdown section for ``summary-latest.md`` (empty when
    no snow course was cleaned)."""
    s = read_summary(audit_dir)
    if s is None:
        return ""
    lines = ["", "## Snow-course survey dates (#222)", "",
             (f"Values dated from their survey period instead of `collectionDate`, or left "
              f"in a collision: **{s['values']:,}** at {s['stations']} station(s) "
              f"(listed in `data/audit/{REPORT_CSV}`)."), "",
             "| repair | values | surveys |", "|---|--:|--:|"]
    for repair in (*REASON_FLAGS.values(), UNRESOLVED, UNDATABLE):
        lines.append(f"| `{repair}` | {s['values_by_repair'].get(repair, 0):,} | "
                     f"{s['surveys_by_repair'].get(repair, 0):,} |")
    return "\n".join(lines) + "\n"
