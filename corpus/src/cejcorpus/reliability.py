"""Agreement and detector metrics (nb-07; methodology 4.2 and 4.5).

* ``krippendorff_alpha`` - inter-coder reliability. Stub here; issue #34.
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
import sys
from pathlib import Path

import pandas as pd

from . import schema, stub

# Pre-registered precision thresholds (methodology 4.5; architecture section 14 pilot
# exit thresholds). Labels below threshold stay human-review candidates.
PRECISION_THRESHOLDS: dict[str, float] = {"llm": 0.90, "url_match": 0.95}
# A precision computed on a handful of predictions says little; a type needs at least
# this many predictions in the gold-coded sample before it can be promoted.
MIN_SUPPORT = 30
# Never counted as a data citation without adjudication (methodology 1.4, 4.1).
NEVER_PROMOTE: frozenset[str] = frozenset({"agency_mention_ambiguous"})

GOLD_COLUMNS = ("article_id", "source_id", "citation_type")


# === STUB:MANUAL-ANALYSIS ===  register M8/M9: human double-coding and adjudication.

def krippendorff_alpha(coding, *, level: str = "nominal") -> float:
    """Krippendorff's alpha over a units x coders table. Stub (#34)."""
    raise stub("M8", "Krippendorff's alpha is tracked in issue #34")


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
