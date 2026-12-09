"""Audit: personal information (gating), seed drift, coverage, flags, summary.

- ``privacy`` — GOVERNANCE.md §Personal information in public agency records (#93):
  no published column is on the drop list, no well-type station keeps its name, no
  well coordinate has more than two decimals. A failure is pipeline exit 2.
- ``coverage`` — informational: series in the live inventory but not in the committed
  seed (``new``: regenerate it) and the reverse; in-scope series with no value in the
  window; flag values ``co_pipeline_core.reference`` ``stationflags`` does not define;
  parameter codes not in DWR's ``telemetryparams`` list.
- ``summary`` — ``data/audit/summary-<ts>.md`` (the pipeline also writes ``-latest``).
"""
from __future__ import annotations

import datetime as _dt

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import personal_info, reference

from dwr_telemetry import clean, config, schema, seed


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def _check(name: str, bad: list) -> dict:
    return {"check": name, "ok": not bad, "failures": len(bad), "examples": bad[:5]}


def privacy(frames: dict[str, pd.DataFrame]) -> list[dict]:
    out = [_check(f"{t}: no column on the GOVERNANCE.md drop list",
                  personal_info.personal_columns(df.columns, mixed=True))
           for t, df in frames.items()]
    st = frames.get("stations")
    if st is not None:
        well = clean.is_well(st)
        out.append(_check("stations: stationName blank on well-type stations",
                          list(st.loc[well & st["stationName"].notna(), "abbrev"])))
        out.append(_check("stations: well coordinates rounded to 0.01 degree",
                          list(personal_info.over_precise_rows(st, exempt=~well)["abbrev"])))
    return out


def single_well_cells(frames: dict[str, pd.DataFrame]) -> int | None:
    st = frames.get("stations")
    if st is None:
        return None
    return personal_info.single_well_cells(st[clean.is_well(st)], id_column="abbrev")


def coverage(frames: dict[str, pd.DataFrame], *, full_inventory: bool = True) -> list[dict]:
    out = []
    committed = seed.load_series()
    s = frames.get("series")
    if s is not None:
        out.append(_check("series: in the committed seed",
                          [f"{a}/{p}" for a, p in s.loc[s["scope"] == "new", ["abbrev", "parameter"]]
                           .itertuples(index=False)]))
        if full_inventory:
            live = set(zip(s["abbrev"], s["parameter"]))
            gone = [f"{a}/{p}" for a, p in zip(committed["abbrev"], committed["parameter"])
                    if (a, p) not in live]
            out.append(_check("seed: series still in the live inventory", gone))
    d = frames.get("telemetry_daily")
    if d is not None:
        have = set(zip(d["abbrev"], d["parameter"]))
        scoped = seed.in_scope(committed)
        if not full_inventory and s is not None:  # demo: only the stations in the fixture
            scoped = scoped[scoped["abbrev"].isin(set(s["abbrev"]))]
        empty = [f"{a}/{p}" for a, p in zip(scoped["abbrev"], scoped["parameter"])
                 if (a, p) not in have]
        out.append(_check("in-scope series with a value in the window", empty))
        flags = reference.load("stationflags")
        for col, letter in (("flagA", "A"), ("flagB", "B")):
            known = set(flags.loc[(flags["dataSource"] == "DWR") & (flags["flagColumn"] == letter),
                                  "flag"])
            vals = set(d[col].dropna().astype(str)) - known
            out.append(_check(f"telemetry_daily: {col} defined in stationflags (DWR)", sorted(vals)))
    p = frames.get("parameters")
    if p is not None:
        out.append(_check("parameters: code in DWR telemetryparams",
                          sorted(p.loc[~p["in_reference"].astype(bool), "parameter"])))
    return out


def summary(frames: dict[str, pd.DataFrame], checks: list[dict], cover: list[dict],
            run_info: dict) -> str:
    L = [f"# telemetry audit — {_ts()}", ""]
    L += [f"- **{k}:** {v}" for k, v in run_info.items()]
    L += ["", "## Tables", "", "| table | rows |", "|---|--:|"]
    L += [f"| `{n}` | {len(frames[n]):,} |" for n in schema.TABLES if n in frames]
    s = frames.get("series")
    if s is not None:
        L += ["", "## Series by scope", "", "| scope | series |", "|---|--:|"]
        L += [f"| {k} | {v:,} |" for k, v in s["scope"].value_counts().items()]
    d = frames.get("telemetry_daily")
    if d is not None and len(d):
        L += ["", "## Daily values by parameter (top 20)", "",
              "| parameter | stations | days | first | last |", "|---|--:|--:|---|---|"]
        g = d.groupby("parameter").agg(stations=("abbrev", "nunique"), days=("measDate", "size"),
                                       first=("measDate", "min"), last=("measDate", "max"))
        for par, r in g.sort_values("days", ascending=False).head(20).iterrows():
            L.append(f"| {par} | {r.stations} | {r.days:,} | {r['first']} | {r['last']} |")
    L += ["", "## Personal information (gating, GOVERNANCE.md #93)", "",
          "| check | result | failures | examples |", "|---|---|--:|---|"]
    L += [f"| {c['check']} | {'ok' if c['ok'] else 'FAIL'} | {c['failures']} "
          f"| {', '.join(map(str, c['examples']))} |" for c in checks]
    cells = single_well_cells(frames)
    if cells is not None:
        L += ["", f"Residual risk: **{cells:,}** 0.01-degree cells hold exactly one well station."]
    L += ["", "## Coverage (informational)", "", "| check | result | gaps | examples |",
          "|---|---|--:|---|"]
    L += [f"| {c['check']} | {'ok' if c['ok'] else 'gaps'} | {c['failures']} "
          f"| {', '.join(map(str, c['examples']))} |" for c in cover]
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    return text
