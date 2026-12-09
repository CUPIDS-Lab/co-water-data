# Validating the citation detector (#35)

The LLM half of the detector (Stage B) must not produce authoritative labels until it
has been measured against a hand-coded gold standard (`context/methodology.md` section
4.5). This page documents the guardrails that run on every LLM answer, the file formats
the validation harness reads, how it scores, and the rule for promoting labels.

**Status:** the guardrails, harness, and promotion rule are code with tests on synthetic
text. No validation has been run: there is no gold standard yet (it needs the codebook,
#34, and human coders), and the LLM client (`detect.llm_classify`, register M7) is a stub
behind the ingest gate.

## 1. Guardrails on every LLM answer

`detect.apply_llm_guardrails(raw, article_id, article_text, allowed_source_ids, model=...,
prompt_version=...)` runs these in order and returns `accepted` and `rejected` lists.
Each rejection carries a `rejection_reason`, so a run can report how often the model
was caught.

| Check | Rejects | Reason code |
|---|---|---|
| Output contract | Items that are not objects, or lack `source_id` / `citation_type` | `malformed` |
| Closed set: source | A `source_id` not in the 56-source catalog. Never mapped to a near match. | `closed_set_source` |
| Closed set: type | A `citation_type` outside the six codebook types | `closed_set_type` |
| Quote present | An empty or missing `quote` | `missing_quote` |
| Quote length | A quote under 20 characters (too short to show what was attributed) | `quote_too_short` |
| Quote span | A quote that does not occur verbatim in the article text | `quote_not_in_text` |
| One label per pair | A second assertion for the same (article, source) | `duplicate_source` |

**Verbatim** means case-sensitive, character-for-character, with two tolerances only:
runs of whitespace (line breaks, double spaces) and typographic equivalents (curly vs
straight quotes, en or em dash vs hyphen, non-breaking spaces). Ellipses, paraphrase,
changed numbers, and fragments stitched together all fail. The stored `evidence_quote`
is the span copied from the article (with `quote_start`/`quote_end` offsets), not the
model's copy.

Accepted items are shaped as `citations` rows with `detection_method = 'llm'`,
`verification_status = 'auto'` (a candidate), `attribution_strength` from the type, and
the `model` and `prompt_version` that produced them (both required).

Short evidence quotes are excerpts for verification. The public site shows metadata,
short excerpts, and archived links only (`GOVERNANCE.md`).

## 2. Gold-standard file format

CSV, UTF-8, one header row. Built by human coders from the codebook (#34) and
adjudicated to one label per (article, source) before scoring.

| Column | Required | Meaning |
|---|---|---|
| `article_id` | yes | The coded article (corpus surrogate key). |
| `source_id` | see below | A catalog source the article cites. |
| `citation_type` | see below | The adjudicated type, one of the six codebook values. |
| `coder_id`, `codebook_version`, ... | no | Extra columns are allowed and ignored. |

- One row per (article, cited source). Duplicate pairs are an error.
- An article that was coded and cites **no** catalog source gets one row with blank
  `source_id` and blank `citation_type`. It counts as coded, so predictions on it score
  as false positives. Leaving it out would hide those false positives.
- `source_id` and `citation_type` are both set or both blank.
- `load_gold(path, allowed_source_ids=...)` checks all of this and, given the catalog
  IDs, rejects unknown sources.

`gold_from_coding(df)` builds the same table from `coding` rows with `is_gold = 1`.

**Predictions** are any table with `article_id`, `source_id`, `citation_type`, and
`detection_method` (for example an export of `citations`).

## 3. Scoring

`reliability.precision_recall(pred, gold, detection_method="llm")` scores only articles
in the gold standard (predictions on other articles are counted in `n_pred_unscored`)
and reports:

- **presence** - the right source, type ignored;
- **overall** - the right source and the right `citation_type`;
- **per_type** - the same split by type. A wrong-type prediction is a false positive for
  the predicted type and a false negative for the gold type.

Each view gives TP, FP, FN, precision, recall, and F1. A metric with a zero denominator
is reported as `n/a`, not 0.

## 4. Promotion rule

`reliability.promotion_decision(metrics, threshold=0.90, min_support=30)` decides per
`citation_type`:

- promote only if precision >= the threshold **and** the type has at least
  `min_support` scored predictions;
- `agency_mention_ambiguous` is never promoted (it always needs adjudication);
- a type with no predictions is not promoted.

Thresholds are pre-registered in `config.example.yaml`: `0.90` for the LLM (methodology
4.5) and `0.95` for Stage-A URL matching (architecture section 14 pilot exit). The
`min_support` of 30 is this scaffold's proposal; confirm or change it when the
thresholds are pre-registered, before the first scored run.

`reliability.promote(citations, decision, detection_method="llm")` then sets
`verification_status = 'auto_promoted'` only on rows from that method that are still
`'auto'`, have evidence, and have a promoted type. Every other candidate stays `'auto'`
for human review in nb-07.

## 5. Running it

```bash
uv run python -m cejcorpus.reliability evaluate \
    --pred citations.csv --gold gold.csv --method llm \
    --out data/audit/detector-validation.md
```

The report is a Markdown table of every view with the promotion decision and its
reason. `data/audit/` is git-ignored; attach the report to the run record.

## 6. What remains

1. A gold standard: a stratified sample (outlet x theme x year) hand-coded with the
   codebook (#34) and adjudicated (register M8, M9).
2. The Stage-B client and prompt (register M7), with the model and prompt version
   logged on every row.
3. A real scored run, reported per `citation_type` and overall, before any LLM label is
   stored as more than a candidate.
4. Pre-registration of the thresholds and `min_support` (decision log) before that run.
