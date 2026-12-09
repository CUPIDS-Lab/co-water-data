"""Audit: the personal-information rule (gating), join coverage, cross-check, summary.

- ``privacy``  — GOVERNANCE.md §Personal information in public agency records (#93):
  no published column is on the drop list, no well row keeps a name, an alias or a
  UTM coordinate, and no well coordinate has more than two decimals. Any failure is
  pipeline exit 2. Also reports the residual risk the rule names: how many
  0.01-degree cells hold exactly one well.
- ``coverage`` — informational joins: every diversion record's
  ``(wdid, waterClassNum)`` has a water class; every water class's WDID is in the
  structures list; every conveyance-seed WDID is in the structures list; observation
  codes the reference lookup does not define; the provisional share.
- ``summary``  — ``data/audit/summary-<ts>.md`` and ``summary-latest.md``.
"""
from __future__ import annotations

import datetime as _dt

import pandas as pd
from co_pipeline_core import audit as _coreaudit
from co_pipeline_core import personal_info

from dwr_structures import clean, config, crosscheck, schema, seed


def _ts() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def profile_raw() -> str:
    return _coreaudit.profile_raw(config.ORIGINAL, config.AUDIT)


def _check(name: str, bad: list) -> dict:
    return {"check": name, "ok": not bad, "failures": len(bad), "examples": bad[:5]}


# ── personal information (gating) ────────────────────────────────────────────
def privacy(frames: dict[str, pd.DataFrame]) -> list[dict]:
    out = []
    for table, df in frames.items():
        out.append(_check(f"{table}: no column on the GOVERNANCE.md drop list",
                          personal_info.personal_columns(df.columns, mixed=True)))
    st = frames.get("structures")
    if st is not None:
        well = clean.is_well(st)
        for col in ["structureName", "utmX", "utmY"] + clean.EXTRA_WELL_ROW_BLANK:
            bad = list(st.loc[well & st[col].notna(), "wdid"])
            out.append(_check(f"structures: {col} blank on well rows", bad))
        over = personal_info.over_precise_rows(st, exempt=~well)
        out.append(_check("structures: well coordinates rounded to 0.01 degree",
                          list(over["wdid"])))
    return out


def single_well_cells(frames: dict[str, pd.DataFrame]) -> int | None:
    st = frames.get("structures")
    if st is None:
        return None
    return personal_info.single_well_cells(st[clean.is_well(st)], id_column="wdid")


# ── coverage (informational) ─────────────────────────────────────────────────
def coverage(frames: dict[str, pd.DataFrame]) -> list[dict]:
    out = []
    st, wc = frames.get("structures"), frames.get("water_classes")
    if wc is not None:
        classes = set(zip(wc["wdid"], wc["waterClassNum"]))
        for t in ("diversions_annual", "diversions_monthly", "diversions_daily"):
            if t in frames:
                d = frames[t]
                bad = sorted({f"{a}/{b}" for a, b in zip(d["wdid"], d["waterClassNum"])
                              if (a, b) not in classes})
                out.append(_check(f"{t}: (wdid, waterClassNum) in water_classes", bad))
        if st is not None:
            known = set(st["wdid"])
            out.append(_check("water_classes: wdid in structures",
                              sorted(set(wc["wdid"]) - known)))
    if st is not None:
        # only the seed WDIDs in districts this run pulled (a demo or district run is partial)
        conv = seed.load_conveyances()
        pulled = {str(d) for d in st["waterDistrict"].dropna().unique()}
        scoped = set(conv.loc[conv["waterDistrict"].isin(pulled), "wdid"].dropna())
        out.append(_check("conveyance seed: wdid in structures (districts pulled)",
                          sorted(scoped - set(st["wdid"]))))
    for t in ("diversions_annual", "diversions_monthly", "diversions_daily"):
        if t in frames:
            d = frames[t]
            unknown = sorted(set(d.loc[d["obsCodeLong"].isna() & d["obsCode"].notna(),
                                       "obsCode"]))
            out.append(_check(f"{t}: obsCode defined in divrecobservationcodes", unknown))
    return out


def provisional_share(frames: dict[str, pd.DataFrame]) -> dict[str, float]:
    out = {}
    for t in ("diversions_annual", "diversions_monthly", "diversions_daily"):
        if t in frames and len(frames[t]):
            s = frames[t]["approvalStatus"].astype("string").str.lower()
            out[t] = round(float((s == "provisional").mean()) * 100, 1)
    return out


# ── summary ──────────────────────────────────────────────────────────────────
def summary(frames: dict[str, pd.DataFrame], checks: list[dict], cover: list[dict],
            cross: pd.DataFrame | None, run_info: dict) -> str:
    L = [f"# structures audit — {_ts()}", ""]
    for k, v in run_info.items():
        L.append(f"- **{k}:** {v}")
    L += ["", "## Tables", "", "| table | rows |", "|---|--:|"]
    for name in schema.TABLES:
        if name in frames:
            L.append(f"| `{name}` | {len(frames[name]):,} |")
    st = frames.get("structures")
    if st is not None and len(st):
        L += ["", "## Structures by type", "", "| structureType | structures | active (ciuCode A) |",
              "|---|--:|--:|"]
        g = st.groupby(st["structureType"].fillna("(blank)"))
        for typ, sub in sorted(g, key=lambda kv: -len(kv[1])):
            L.append(f"| {typ} | {len(sub):,} | {(sub['ciuCode'] == 'A').sum():,} |")
    L += ["", "## Personal information (gating, GOVERNANCE.md #93)", "",
          "| check | result | failures | examples |", "|---|---|--:|---|"]
    for c in checks:
        L.append(f"| {c['check']} | {'ok' if c['ok'] else 'FAIL'} | {c['failures']} "
                 f"| {', '.join(map(str, c['examples']))} |")
    cells = single_well_cells(frames)
    if cells is not None:
        L += ["", f"Residual risk: **{cells:,}** 0.01-degree cells hold exactly one well."]
    L += ["", "## Coverage (informational)", "", "| check | result | gaps | examples |",
          "|---|---|--:|---|"]
    for c in cover:
        L.append(f"| {c['check']} | {'ok' if c['ok'] else 'gaps'} | {c['failures']} "
                 f"| {', '.join(map(str, c['examples']))} |")
    for t, pct in provisional_share(frames).items():
        L.append(f"\n- `{t}`: {pct}% of records provisional")
    L += ["", "## Telemetry vs diversion records (informational)", ""]
    if cross is None or cross.empty:
        L.append("Not run (needs `CDSS_API_KEY` in live mode, or no overlapping months).")
    else:
        s = crosscheck.summarize(cross)
        L += [(f"{len(s)} structure(s), {len(cross)} month(s) compared; "
               f"{int(s['within_tolerance'].sum())} month(s) within 5%."), "",
              "| wdid | station | months | complete | within 5% | median abs diff % |",
              "|---|---|--:|--:|--:|--:|"]
        for r in s.sort_values("median_abs_diff_pct", ascending=False).head(25).itertuples():
            L.append(f"| {r.wdid} | {r.abbrev} | {r.months} | {r.complete_months} "
                     f"| {r.within_tolerance} | {r.median_abs_diff_pct} |")
    text = "\n".join(L) + "\n"
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    (config.AUDIT / f"summary-{_ts()}.md").write_text(text)
    return text
