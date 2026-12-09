"""Decode DWR's ``adjudicationType`` and ``planType`` codes (issue #143).

**Adjudication types.** The legend is DWR's own: the **Water Rights Transactions
data dictionary** (``Terms - Water Rights - Transactions``,
https://dwr.state.co.us/Tools/WaterRights/TransactionsDataDictionary/GetDataDictionary),
the page linked from the Transactions tool. Its "Adjudication Type" row reads
``A - Absolute, AB - Abandoned, AP - Alternate Point, C - Conditional, CA -
Conditional Made Absolute, EX - Exchange, O - Original, S - Supplemental, TF -
Transfer from, TT - Transfer to``. The REST help pages carry no legend.

**Plan types.** The same page defines "Plan Type" only as "Type of association
plan", with no code list. The legend for ``A`` and ``R`` comes from the State's
CDSS HydroBase Java library (OpenCDSS ``cdss-lib-dmi-hydrobase-java``,
``HydroBase_TableModel_Transact``), which labels HydroBase's ``transact.aug_role``
column: "Describes the amount as related to an augmentation plan, whereby the
structure is either Augmenting (A) or Replacing (R); if applicable." HydroBase
shows that code beside the plan's water district and ID (``plan_wd``,
``plan_id``), the pair the REST API serves as ``planWdid``; ``aug_role`` is the
only plan code in HydroBase's transaction table, so ``planType`` is read as that
column. DWR has not stated this match, and the library lists no meaning for
``E``, ``P`` or ``0``: those stay **undecoded** in ``data/lookups/plan-types.csv``.
No meaning is guessed from the letters.

Both lookups are seeds, written only by ``scripts/build_code_lookups.py``.
"""
from __future__ import annotations

import html
import re

import pandas as pd

from water_rights import config

DICTIONARY_URL = ("https://dwr.state.co.us/Tools/WaterRights/TransactionsDataDictionary/"
                  "GetDataDictionary")
#: The HydroBase library file with the ``aug_role`` legend, pinned to the commit read
#: on 2026-12-09.
HYDROBASE_COMMIT = "58f4336a3996c866c601193f6ec9befffbcb0dc6"
HYDROBASE_PATH = "src/DWR/DMI/HydroBaseDMI/HydroBase_TableModel_Transact.java"
HYDROBASE_URL = (f"https://github.com/OpenCDSS/cdss-lib-dmi-hydrobase-java/blob/"
                 f"{HYDROBASE_COMMIT}/{HYDROBASE_PATH}#L566-L569")
HYDROBASE_RAW_URL = (f"https://raw.githubusercontent.com/OpenCDSS/cdss-lib-dmi-hydrobase-java/"
                     f"{HYDROBASE_COMMIT}/{HYDROBASE_PATH}")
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
_TIP = re.compile(r"tips\[\d+\]\s*=\s*(.*?);\s*\n", re.DOTALL)
_JAVA_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
_ROLE = re.compile(r"\b([A-Z][a-z]+) \(([A-Z0-9]{1,3})\)")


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


def hydrobase_aug_role_legend(java_source: str) -> tuple[str, list[tuple[str, str]]]:
    """``(tooltip text, [(code, meaning), ...])`` for HydroBase's ``aug_role`` column.

    Reads the column tooltips in ``HydroBase_TableModel_Transact.java``: the one
    that mentions an augmentation plan and lists ``Word (CODE)`` pairs. The file
    repeats it once per table layout; every copy must agree, or this raises."""
    found = set()
    for stmt in _TIP.findall(java_source):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", "".join(_JAVA_STRING.findall(stmt))))
        text = text.strip()
        if "augmentation plan" in text and _ROLE.search(text):
            found.add(text)
    if len(found) != 1:
        raise ValueError(f"expected one augmentation-plan role tooltip, found {len(found)}")
    text = found.pop()
    pairs = [(code, word) for word, code in _ROLE.findall(text)]
    if len({c for c, _ in pairs}) != len(pairs):
        raise ValueError("duplicate code in the HydroBase aug_role tooltip")
    return text, pairs


def build_lookups(page: str, retrieved: str,
                  hydrobase_source: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The two seed tables from DWR's data-dictionary page and the HydroBase library file."""
    rows = dictionary_rows(page)
    if "Adjudication Type" not in rows or "Plan Type" not in rows:
        raise ValueError("data-dictionary page has no 'Adjudication Type' / 'Plan Type' row")
    adj = pd.DataFrame(
        [{"code": c, "meaning": m, "status": "decoded", "source_url": DICTIONARY_URL,
          "retrieved": retrieved, "note": ""} for c, m in parse_legend(rows["Adjudication Type"])],
        columns=LOOKUP_COLUMNS)
    plan_def = rows["Plan Type"]
    if "-" in plan_def:   # DWR has published a legend since 2026-12-09: stop and review
        raise ValueError(f"'Plan Type' now reads {plan_def!r}; decode it from DWR's page "
                         "instead of the HydroBase library")
    tip, roles = hydrobase_aug_role_legend(hydrobase_source)
    roles = dict(roles)
    if set(roles) - set(OBSERVED_PLAN_TYPES):
        raise ValueError(f"HydroBase lists aug_role codes not seen in planType: {sorted(roles)}")
    plan = []
    for c, n in OBSERVED_PLAN_TYPES.items():
        count = f"{n:,} transactions on 2026-12-09."
        if c in roles:
            plan.append({
                "code": c, "meaning": roles[c], "status": "decoded", "source_url": HYDROBASE_URL,
                "retrieved": retrieved,
                "note": (f"CDSS HydroBase library, transact.aug_role tooltip: '{tip}' REST planType "
                         "is matched to aug_role by field correspondence (HydroBase shows it beside "
                         "plan WD and ID, which REST serves as planWdid); DWR has not stated the "
                         f"match. {count}")})
        else:
            plan.append({
                "code": c, "meaning": "", "status": "undecoded", "source_url": DICTIONARY_URL,
                "retrieved": retrieved,
                "note": (f"DWR defines Plan Type only as '{plan_def}'; no code list published, "
                         f"and the HydroBase aug_role legend lists only {', '.join(roles)}. "
                         f"{count}")})
    return adj, pd.DataFrame(plan, columns=LOOKUP_COLUMNS)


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


def decoded_plan_legend(path=PLAN_TYPES_CSV) -> dict[str, str]:
    """``{code: meaning}`` (lower case) for the decoded plan types."""
    df = load(path)
    ok = df[df.status == "decoded"]
    return dict(zip(ok["code"], ok["meaning"].str.lower()))


def decode_plan_type(code, legend: dict[str, str] | None = None) -> str | None:
    """``"A"`` → ``"augmenting"``. An undecoded or unknown code gives ``None``, not the
    code, so a letter is never mistaken for a label; the audit counts those rows."""
    if not isinstance(code, str) or not code.strip():
        return None
    legend = decoded_plan_legend() if legend is None else legend
    return legend.get(code.strip())
