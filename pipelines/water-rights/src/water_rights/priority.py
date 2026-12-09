"""Priority arithmetic: the DWR administration number.

DWR ranks every water right in a division by one number, the **administration
number** ("admin number"); the smaller it is, the more senior the right. It is
built from two dates, counted in days since **December 31, 1849**:

- If the right has no previous adjudication date, or its appropriation date is
  *later* than the previous adjudication date::

      admin = days(appropriation date) + 0.00000

- If the appropriation date is the same as or *earlier* than the previous
  adjudication date (the right was "postponed": adjudicated after other rights on
  the stream, so it is junior to all of them, whatever its appropriation date)::

      admin = days(previous adjudication date) + days(appropriation date) / 100000

``orderNumber`` breaks ties between rights with identical admin numbers.

Worked example from this pipeline's test fixture (Anderson Ditch, WDID 0600501,
Boulder Creek): appropriation 1904-11-04, previous adjudication 1907-03-13. The
appropriation is earlier than the previous adjudication, so the right is
postponed: days(1907-03-13) = 20890 and days(1904-11-04) = 20031, giving
**20890.20031**, which is DWR's ``adminNumber`` for that right. The ditch's
original 1860-10-01 right has no previous adjudication: days(1860-10-01) = **3927**.

Some rights (most exchanges, nontributary groundwater, exempt wells and some
pre-1972 wells) are tabulated by other rules, so a recomputed number will not
always match. :func:`check` reports the share that does; it is a data-quality
signal, not a correction. Background: ``docs/reference/colorado-water/01-foundations.md`` §8.
"""
from __future__ import annotations

import datetime as _dt

import pandas as pd

EPOCH = _dt.date(1849, 12, 31)


def days(d) -> int:
    """Days from 1849-12-31 to ``d`` (a ``date`` or an ISO ``YYYY-MM-DD`` string)."""
    if isinstance(d, str):
        d = _dt.date.fromisoformat(d[:10])
    return (d - EPOCH).days


def admin_number(appropriation, prior_adjudication=None) -> float:
    """Recompute DWR's admin number from the two dates (see the module docstring)."""
    a = days(appropriation)
    if prior_adjudication is None or (isinstance(prior_adjudication, float)
                                      and pd.isna(prior_adjudication)):
        return float(a)
    p = days(prior_adjudication)
    if a > p:
        return float(a)
    return round(p + a / 100000, 5)


def check(df: pd.DataFrame) -> pd.DataFrame:
    """Recompute the admin number for each row that has an appropriation date.

    Returns ``df`` with ``admin_number_recomputed`` and ``admin_number_matches``
    (True when DWR's ``admin_number`` equals the recomputation to 5 decimals).
    """
    out = df.copy()

    def _one(r):
        if pd.isna(r["appropriation_date"]):
            return pd.NA
        prior = r["prior_adjudication_date"]
        return admin_number(r["appropriation_date"], None if pd.isna(prior) else prior)

    out["admin_number_recomputed"] = out.apply(_one, axis=1) if len(out) else pd.Series(dtype=float)
    rec = pd.to_numeric(out["admin_number_recomputed"], errors="coerce")
    out["admin_number_matches"] = (rec.round(5) == pd.to_numeric(out["admin_number"]).round(5))
    return out
