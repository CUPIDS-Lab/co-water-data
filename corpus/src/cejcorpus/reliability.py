"""Agreement and detector metrics (nb-07; methodology 4.2 and 4.5).

* ``krippendorff_alpha`` / ``alpha_from_coding`` / ``coder_clearance`` /
  ``double_coding_sample`` - inter-coder reliability and the double-coding plan
  (issue #34; ``docs/codebook.md`` Part C).
* ``precision_recall`` / ``promotion_decision`` / ``promote`` - validation of the
  citation detector against a hand-coded gold standard, and the pre-registered rule
  for when its labels may be stored without human review (issue #35).

The gold standard itself (register M8) and adjudication (M9) are human work; this
module only measures. File formats are documented in ``docs/detector-validation.md``.

Command line::

    uv run python -m cejcorpus.reliability evaluate --pred citations.csv \\
        --gold gold.csv --method llm --out data/audit/detector-validation.md
"""
from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from . import schema

# Pre-registered precision thresholds (methodology 4.5; architecture section 14 pilot
# exit thresholds). Labels below threshold stay human-review candidates.
PRECISION_THRESHOLDS: dict[str, float] = {"llm": 0.90, "url_match": 0.95}
# A precision computed on a handful of predictions says little; a type needs at least
# this many predictions in the gold-coded sample before it can be promoted.
MIN_SUPPORT = 30
# Never counted as a data citation without adjudication (methodology 1.4, 4.1).
NEVER_PROMOTE: frozenset[str] = frozenset({"agency_mention_ambiguous"})

GOLD_COLUMNS = ("article_id", "source_id", "citation_type")


ALPHA_THRESHOLD = 0.80          # methodology 4.2; 0.667-0.80 only for exploratory fields
DOUBLE_CODE_FRACTION = 0.10     # communication-research convention (methodology 4.2)
NO_CITATION = "none"            # the value for "this source is not cited" when scoring
LEVELS = ("nominal", "ordinal", "interval")


# === STUB:MANUAL-ANALYSIS ===  register M8/M9: the coding and adjudication are human.
# Everything below only measures what coders produced.

def _units(data) -> list[list]:
    """Normalize reliability data to a list of units, each a list of non-missing values.

    Accepts a units x coders ``DataFrame`` (NaN = not coded) or a sequence of
    per-unit sequences (``None``/NaN = not coded).
    """
    rows = data.itertuples(index=False) if isinstance(data, pd.DataFrame) else data
    out = []
    for row in rows:
        vals = [v for v in row if v is not None and not (isinstance(v, float) and math.isnan(v))]
        out.append(vals)
    return out


def krippendorff_alpha(data, *, level: str = "nominal",
                       categories: Sequence | None = None) -> float:
    """Krippendorff's alpha (coincidence-matrix form; Krippendorff 2011).

    ``data`` is units x coders (see ``_units``); any number of coders, missing values
    allowed. Units with fewer than two values are not pairable and are ignored.
    ``level`` is ``nominal`` (``citation_type``), ``ordinal`` (``attribution_strength``)
    or ``interval``. For ``ordinal``, ``categories`` gives the rank order (default:
    sorted values). Returns ``nan`` when alpha is undefined: no pairable units, or every
    pairable value identical (no expected disagreement).
    """
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}")
    units = [u for u in _units(data) if len(u) >= 2]
    if not units:
        return math.nan
    values = list(categories) if categories is not None else sorted({v for u in units for v in u})
    index = {v: i for i, v in enumerate(values)}
    missing = {v for u in units for v in u} - set(index)
    if missing:
        raise ValueError(f"values not in categories: {sorted(missing, key=str)}")
    k = len(values)
    o = np.zeros((k, k))
    for u in units:
        m = len(u)
        counts = np.zeros(k)
        for v in u:
            counts[index[v]] += 1
        # pairs (c, k) from different coders within the unit, weighted 1/(m-1)
        o += (np.outer(counts, counts) - np.diag(counts)) / (m - 1)
    n_c = o.sum(axis=1)
    n = n_c.sum()
    if level == "nominal":
        delta = 1.0 - np.eye(k)
    elif level == "interval":
        x = np.array(values, dtype=float)
        delta = (x[:, None] - x[None, :]) ** 2
    else:  # ordinal: squared sum of marginals between the ranks
        cum = np.concatenate([[0.0], np.cumsum(n_c)])
        delta = np.zeros((k, k))
        for c in range(k):
            for g in range(k):
                lo, hi = min(c, g), max(c, g)
                delta[c, g] = (cum[hi + 1] - cum[lo] - (n_c[c] + n_c[g]) / 2) ** 2
    expected = (np.outer(n_c, n_c) * delta).sum()
    if expected == 0:
        return math.nan
    return float(1.0 - (n - 1) * (o * delta).sum() / expected)


def reliability_table(coding: pd.DataFrame, *, field: str = "citation_type",
                      rounds: Sequence[str] | None = None) -> pd.DataFrame:
    """Pivot ``coding`` rows to units x coders for ``krippendorff_alpha``.

    A unit is an (article, catalog source) pair. Coders record only the sources they
    judge cited (an article with none gets one row with a null ``source_id``), so
    absence is implicit: for every article a coder coded, any pair that
    another coder flagged and this coder did not gets ``NO_CITATION``. A coder who did
    not code the article is missing (NaN), not ``NO_CITATION``. A null ``citation_type``
    row is an explicit ``NO_CITATION``.
    """
    df = coding if rounds is None else coding[coding["round"].isin(rounds)]
    df = df[["article_id", "source_id", "coder_id", field]].copy()
    df[field] = df[field].where(df[field].notna() & (df[field] != ""), NO_CITATION)
    # every row marks its article as coded by that coder, including a row with a null
    # source_id ("coded; no catalog source cited")
    coded = df.groupby("article_id")["coder_id"].apply(set).to_dict()
    df = df[df["source_id"].notna() & (df["source_id"] != "")]
    pairs = df[["article_id", "source_id"]].drop_duplicates()
    coders = sorted(df["coder_id"].unique())
    given = {(r.article_id, r.source_id, r.coder_id): getattr(r, field)
             for r in df.itertuples(index=False)}
    rows = []
    for a, s_ in pairs.itertuples(index=False):
        rows.append([given.get((a, s_, c), NO_CITATION) if c in coded[a] else np.nan
                     for c in coders])
    index = pd.MultiIndex.from_frame(pairs, names=["article_id", "source_id"])
    return pd.DataFrame(rows, index=index, columns=coders, dtype=object)


def alpha_from_coding(coding: pd.DataFrame, *, field: str = "citation_type",
                      rounds: Sequence[str] | None = None) -> float:
    """Nominal alpha on ``citation_type`` (with ``NO_CITATION``) over ``coding`` rows."""
    return krippendorff_alpha(reliability_table(coding, field=field, rounds=rounds))


def coder_clearance(coding: pd.DataFrame, reference: pd.DataFrame, *,
                    threshold: float = ALPHA_THRESHOLD, field: str = "citation_type"
                    ) -> pd.DataFrame:
    """Per coder: alpha against the adjudicated reference on a calibration batch.

    ``coding`` holds the coders' calibration rows; ``reference`` holds the adjudicated
    labels for the same articles (same columns, any ``coder_id``). Each coder is paired
    with the reference as a two-coder reliability table. A coder is cleared for solo
    coding only if alpha >= ``threshold``; an undefined alpha does not clear.
    """
    ref = reference.assign(coder_id="__reference__")
    out = []
    for coder, rows in coding.groupby("coder_id"):
        arts = set(rows["article_id"])
        table = reliability_table(pd.concat([rows, ref[ref["article_id"].isin(arts)]]),
                                  field=field)
        a = krippendorff_alpha(table)
        out.append({"coder_id": coder, "n_articles": len(arts), "n_units": len(table),
                    "alpha": a, "cleared": bool(not math.isnan(a) and a >= threshold)})
    return pd.DataFrame(out, columns=["coder_id", "n_articles", "n_units", "alpha", "cleared"])


def double_coding_sample(articles: pd.DataFrame, *, fraction: float = DOUBLE_CODE_FRACTION,
                         strata: Sequence[str] = ("outlet_id", "theme", "year"),
                         seed: int = 0) -> pd.DataFrame:
    """Draw the double-coding subsample: ``fraction`` of each stratum, at least one each.

    Deterministic for a given ``seed`` (record the seed in the run manifest). Strata
    default to outlet x theme x year (methodology 4.5).
    """
    if not 0 < fraction <= 1:
        raise ValueError("fraction must be in (0, 1]")
    parts = []
    for _, group in articles.groupby(list(strata), sort=True, dropna=False):
        n = max(1, math.ceil(len(group) * fraction))
        parts.append(group.sample(n=n, random_state=seed))
    return pd.concat(parts).sort_index() if parts else articles.iloc[0:0]


# --- Gold standard -----------------------------------------------------------------

def load_gold(path: Path | str, *, allowed_source_ids: set[str] | None = None
              ) -> pd.DataFrame:
    """Read and validate a gold-standard CSV (format: ``docs/detector-validation.md``).

    One row per (article, cited source) with its ``citation_type``. An article that was
    coded and cites no catalog source has one row with blank ``source_id`` and
    ``citation_type``, so it still counts as coded (its predictions are false positives).
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return validate_gold(df, allowed_source_ids=allowed_source_ids)


def validate_gold(df: pd.DataFrame, *, allowed_source_ids: set[str] | None = None
                  ) -> pd.DataFrame:
    missing = [c for c in GOLD_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"gold standard: missing column(s) {missing}")
    df = df.copy()
    for c in GOLD_COLUMNS:
        df[c] = df[c].fillna("").astype(str).str.strip()
    if (df["article_id"] == "").any():
        raise ValueError("gold standard: every row needs an article_id")
    blank_src, blank_type = df["source_id"] == "", df["citation_type"] == ""
    if (blank_src != blank_type).any():
        raise ValueError("gold standard: source_id and citation_type must be both set "
                         "or both blank (blank = coded, no citation)")
    bad = sorted(set(df.loc[~blank_type, "citation_type"]) - set(schema.CITATION_TYPES))
    if bad:
        raise ValueError(f"gold standard: unknown citation_type(s) {bad}")
    if allowed_source_ids is not None:
        outside = sorted(set(df.loc[~blank_src, "source_id"]) - set(allowed_source_ids))
        if outside:
            raise ValueError(f"gold standard: source_id(s) not in the catalog {outside}")
    dup = df[~blank_src].duplicated(["article_id", "source_id"])
    if dup.any():
        raise ValueError("gold standard: duplicate (article_id, source_id) rows; adjudicate "
                         "to one label per pair")
    return df


def gold_from_coding(coding: pd.DataFrame) -> pd.DataFrame:
    """Gold standard from ``coding`` table rows with ``is_gold = 1``.

    In ``coding``, a null ``citation_type`` means "this source is not cited"; such rows
    still mark the article as coded.
    """
    gold = coding[coding["is_gold"].astype(int) == 1]
    cited = gold[gold["citation_type"].notna() & (gold["citation_type"] != "")]
    rows = cited[list(GOLD_COLUMNS)].copy()
    uncited = sorted(set(gold["article_id"]) - set(rows["article_id"]))
    rows = pd.concat([rows, pd.DataFrame({"article_id": uncited, "source_id": "",
                                          "citation_type": ""})], ignore_index=True)
    return validate_gold(rows)


# --- Metrics -----------------------------------------------------------------------

def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"tp": tp, "fp": fp, "fn": fn, "n_pred": tp + fp, "n_gold": tp + fn,
            "precision": p, "recall": r, "f1": f1}


def precision_recall(pred: pd.DataFrame, gold: pd.DataFrame, *,
                     detection_method: str | None = None) -> dict:
    """Precision, recall, and F1 of detector output against the gold standard.

    ``pred`` has ``article_id``, ``source_id``, ``citation_type`` (and optionally
    ``detection_method``, used to filter). Only articles present in ``gold`` are
    scored; predictions on other articles are counted in ``n_pred_unscored``.

    Returns three views:

    * ``presence`` - was the right source cited at all (type ignored)?
    * ``overall`` - source and ``citation_type`` both right;
    * ``per_type`` - the same, split by ``citation_type`` (predicted type for false
      positives, gold type for false negatives).
    """
    gold = validate_gold(gold)
    if detection_method is not None and "detection_method" in pred.columns:
        pred = pred[pred["detection_method"] == detection_method]
    pred = pred[list(GOLD_COLUMNS)].astype(str).drop_duplicates(["article_id", "source_id"])
    coded = set(gold["article_id"])
    scored = pred[pred["article_id"].isin(coded)]
    g = gold[gold["source_id"] != ""]

    pred_pairs = set(zip(scored["article_id"], scored["source_id"]))
    gold_pairs = set(zip(g["article_id"], g["source_id"]))
    pred_trip = set(zip(scored["article_id"], scored["source_id"], scored["citation_type"]))
    gold_trip = set(zip(g["article_id"], g["source_id"], g["citation_type"]))

    per_type = {}
    for t in schema.CITATION_TYPES:
        pt = {x for x in pred_trip if x[2] == t}
        gt = {x for x in gold_trip if x[2] == t}
        per_type[t] = _prf(len(pt & gt), len(pt - gt), len(gt - pt))

    return {
        "detection_method": detection_method,
        "n_articles_coded": len(coded),
        "n_pred_unscored": int(len(pred) - len(scored)),
        "presence": _prf(len(pred_pairs & gold_pairs), len(pred_pairs - gold_pairs),
                         len(gold_pairs - pred_pairs)),
        "overall": _prf(len(pred_trip & gold_trip), len(pred_trip - gold_trip),
                        len(gold_trip - pred_trip)),
        "per_type": per_type,
    }


# --- Promotion rule ----------------------------------------------------------------

def promotion_decision(metrics: dict, *, threshold: float, min_support: int = MIN_SUPPORT
                       ) -> dict[str, dict]:
    """Per ``citation_type``: may this detector's labels be stored without review?

    Promote only if precision >= ``threshold`` (pre-registered; 0.90 for the LLM) on at
    least ``min_support`` scored predictions. ``agency_mention_ambiguous`` is never
    promoted. Everything else stays a human-review candidate.
    """
    out = {}
    for t, m in metrics["per_type"].items():
        p, n = m["precision"], m["n_pred"]
        if t in NEVER_PROMOTE:
            ok, why = False, "never auto-counted; requires adjudication"
        elif p is None:
            ok, why = False, "no predictions to score"
        elif n < min_support:
            ok, why = False, f"support {n} < {min_support}"
        elif p < threshold:
            ok, why = False, f"precision {p:.3f} < {threshold:.2f}"
        else:
            ok, why = True, f"precision {p:.3f} >= {threshold:.2f} on {n} predictions"
        out[t] = {"promote": ok, "precision": p, "support": n, "reason": why}
    return out


def promote(citations: pd.DataFrame, decision: dict[str, dict], *, detection_method: str
            ) -> pd.DataFrame:
    """Set ``verification_status = 'auto_promoted'`` on qualifying candidates.

    Only rows from ``detection_method`` that are still ``'auto'``, carry evidence, and
    whose type the decision promotes. All other rows are returned unchanged.
    """
    out = citations.copy()
    promoted_types = {t for t, d in decision.items() if d["promote"]}
    evidence = out["evidence_quote"].fillna("").astype(str).str.strip() != "" \
        if "evidence_quote" in out.columns else False
    mask = ((out["detection_method"] == detection_method)
            & (out["verification_status"] == "auto")
            & out["citation_type"].isin(promoted_types)
            & evidence)
    out.loc[mask, "verification_status"] = "auto_promoted"
    return out


# --- Report ------------------------------------------------------------------------

def _fmt(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def validation_report_markdown(metrics: dict, decision: dict[str, dict], *,
                               threshold: float, min_support: int) -> str:
    method = metrics.get("detection_method") or "all methods"
    lines = [
        f"# Detector validation: {method}",
        "",
        (f"Scored against {metrics['n_articles_coded']} gold-coded articles; "
         f"{metrics['n_pred_unscored']} predictions on uncoded articles were not scored."),
        (f"Promotion rule: precision >= {threshold:.2f} on >= {min_support} predictions; "
         "`agency_mention_ambiguous` is never promoted."),
        "",
        "| View | TP | FP | FN | Precision | Recall | F1 | Promote |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name in ("presence", "overall"):
        m = metrics[name]
        lines.append(f"| {name} | {m['tp']} | {m['fp']} | {m['fn']} | {_fmt(m['precision'])} "
                     f"| {_fmt(m['recall'])} | {_fmt(m['f1'])} | - |")
    for t, m in metrics["per_type"].items():
        d = decision[t]
        lines.append(f"| `{t}` | {m['tp']} | {m['fp']} | {m['fn']} | {_fmt(m['precision'])} "
                     f"| {_fmt(m['recall'])} | {_fmt(m['f1'])} | "
                     f"{'yes' if d['promote'] else 'no'} ({d['reason']}) |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cejcorpus.reliability")
    sub = parser.add_subparsers(dest="cmd", required=True)
    ev = sub.add_parser("evaluate", help="score detector output against a gold standard")
    ev.add_argument("--pred", required=True, type=Path)
    ev.add_argument("--gold", required=True, type=Path)
    ev.add_argument("--method", required=True, choices=sorted(PRECISION_THRESHOLDS))
    ev.add_argument("--threshold", type=float)
    ev.add_argument("--min-support", type=int, default=MIN_SUPPORT)
    ev.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    threshold = args.threshold if args.threshold is not None \
        else PRECISION_THRESHOLDS[args.method]
    pred = pd.read_csv(args.pred, dtype=str, keep_default_na=False)
    metrics = precision_recall(pred, load_gold(args.gold), detection_method=args.method)
    decision = promotion_decision(metrics, threshold=threshold, min_support=args.min_support)
    report = validation_report_markdown(metrics, decision, threshold=threshold,
                                        min_support=args.min_support)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
