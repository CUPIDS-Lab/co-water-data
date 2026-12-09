"""Decode DWR's ``adjudicationType`` codes; list the ``planType`` codes (issue #143).

The legend is DWR's own: the **Water Rights Transactions data dictionary**
(``Terms - Water Rights - Transactions``,
https://dwr.state.co.us/Tools/WaterRights/TransactionsDataDictionary/GetDataDictionary),
the page linked from the Transactions tool. Its "Adjudication Type" row reads
``A - Absolute, AB - Abandoned, AP - Alternate Point, C - Conditional, CA -
Conditional Made Absolute, EX - Exchange, O - Original, S - Supplemental, TF -
Transfer from, TT - Transfer to``. The REST help pages carry no legend.

The same page defines "Plan Type" only as "Type of association plan", with no
code list, and no other DWR source checked publishes one (see
``docs/survey-notes.md``). The plan-type codes seen in the data are therefore
listed as **undecoded** in ``data/lookups/plan-types.csv``; meanings are not
guessed from the letters.

Both lookups are seeds, written only by ``scripts/build_code_lookups.py``.
"""
from __future__ import annotations

import html
import re

import pandas as pd

from water_rights import config

DICTIONARY_URL = ("https://dwr.state.co.us/Tools/WaterRights/TransactionsDataDictionary/"
                  "GetDataDictionary")
ADJUDICATION_TYPES_CSV = config.LOOKUPS / "adjudication-types.csv"
PLAN_TYPES_CSV = config.LOOKUPS / "plan-types.csv"
LOOKUP_COLUMNS = ["code", "meaning", "status", "source_url", "retrieved", "note"]

#: ``planType`` values in the statewide transaction table on 2026-12-09
#: (311,291 rows; 69,735 carry a plan type). Counts are for the record only.
OBSERVED_PLAN_TYPES = {"A": 42791, "R": 26086, "E": 675, "P": 181, "0": 2}

_INVISIBLE = re.compile("[\u200b\u200c\u200d\ufeff\u00a0]")
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL | re.IGNORECASE)
_PAIR = re.compile(r"^([A-Z0-9]{1,3})\s*-\s*(.+)$")


def _text(fragment: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", text)).strip()


def dictionary_rows(page: str) -> dict[str, str]:
    """``{column name: description}`` from a DWR ``GetDataDictionary`` page.

    The legend text carries zero-width spaces (``A\u200b - Absolute\u200b``);
    they are removed."""
    rows = {}
    for row in _ROW.findall(page):
        cells = [_text(c) for c in _CELL.findall(row)]
        if len(cells) >= 2 and cells[0]:
            rows[cells[0]] = cells[1]
    return rows


def parse_legend(description: str) -> list[tuple[str, str]]:
    """``"A - Absolute, AB - Abandoned"`` → ``[("A", "Absolute"), ("AB", "Abandoned")]``.

    Raises if any comma-separated item is not ``CODE - meaning``, so a reworded
    page fails loudly instead of yielding a partial legend."""
    pairs = []
    for item in description.split(","):
        m = _PAIR.match(item.strip())
        if not m:
            raise ValueError(f"not a 'CODE - meaning' item: {item.strip()!r}")
        pairs.append((m.group(1), m.group(2).strip()))
    if len({c for c, _ in pairs}) != len(pairs):
        raise ValueError("duplicate code in legend")
    return pairs


def build_lookups(page: str, retrieved: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The two seed tables from a retrieved data-dictionary page."""
    rows = dictionary_rows(page)
    if "Adjudication Type" not in rows or "Plan Type" not in rows:
        raise ValueError("data-dictionary page has no 'Adjudication Type' / 'Plan Type' row")
    adj = pd.DataFrame(
        [{"code": c, "meaning": m, "status": "decoded", "source_url": DICTIONARY_URL,
          "retrieved": retrieved, "note": ""} for c, m in parse_legend(rows["Adjudication Type"])],
        columns=LOOKUP_COLUMNS)
    plan_def = rows["Plan Type"]
    if "-" in plan_def:   # DWR has published a legend since 2026-12-09: stop and review
        raise ValueError(f"'Plan Type' now reads {plan_def!r}; decode it instead of "
                         "listing the codes as undecoded")
    plan = pd.DataFrame(
        [{"code": c, "meaning": "", "status": "undecoded", "source_url": DICTIONARY_URL,
          "retrieved": retrieved,
          "note": (f"DWR defines Plan Type only as '{plan_def}'; no code list published. "
                   f"{n:,} transactions on 2026-12-09.")}
         for c, n in OBSERVED_PLAN_TYPES.items()],
        columns=LOOKUP_COLUMNS)
    return adj, plan


def load(path=ADJUDICATION_TYPES_CSV) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def decoded_legend(path=ADJUDICATION_TYPES_CSV) -> dict[str, str]:
    """``{code: meaning}`` (lower case) for the decoded adjudication types."""
    df = load(path)
    ok = df[df.status == "decoded"]
    return dict(zip(ok["code"], ok["meaning"].str.lower()))


def decode_adjudication_type(codes, legend: dict[str, str] | None = None) -> str | None:
    """``"S,C"`` → ``"supplemental; conditional"``.

    A code missing from the legend is kept as-is in the output, so the decoded
    text never hides one; :func:`unknown_codes` lists them for the audit."""
    if not isinstance(codes, str) or not codes.strip():
        return None
    legend = decoded_legend() if legend is None else legend
    return "; ".join(legend.get(c.strip(), c.strip()) for c in codes.split(",") if c.strip())


def unknown_codes(values: pd.Series, legend: dict[str, str] | None = None) -> dict[str, int]:
    """Codes in ``values`` (comma-separated) that the legend does not decode, with counts."""
    legend = decoded_legend() if legend is None else legend
    tokens = values.dropna().astype(str).str.split(",").explode().str.strip()
    tokens = tokens[(tokens != "") & ~tokens.isin(legend)]
    return {k: int(v) for k, v in tokens.value_counts().items()}
