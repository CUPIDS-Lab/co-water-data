# cejcorpus: Colorado environmental journalism corpus (stub scaffold)

The reproducible-pipeline layer for the journalist -> article -> data-source-citation
corpus specified in [`context/architecture.md`](../context/architecture.md) and
[`context/methodology.md`](../context/methodology.md). Issue
[#5](https://github.com/CUPIDS-Lab/co-water-data/issues/5).

**Status: stubs only.** The package, notebooks, schema, configuration templates, tests,
and CI dry-run exist. Nothing retrieves, stores, or codes news content. Every function
that would bring article text or journalist records into the project refuses with
`IngestBlockedError` until the blocking governance items are closed:
[#32](https://github.com/CUPIDS-Lab/co-water-data/issues/32) (CEJ contact),
[#33](https://github.com/CUPIDS-Lab/co-water-data/issues/33) (fair-use / ToS review),
[#34](https://github.com/CUPIDS-Lab/co-water-data/issues/34) (codebook + calibration),
[#35](https://github.com/CUPIDS-Lab/co-water-data/issues/35) (LLM detector validation),
[#36](https://github.com/CUPIDS-Lab/co-water-data/issues/36) (QA gates), and
[#83](https://github.com/CUPIDS-Lab/co-water-data/issues/83) (disposal and breach response).

## Why it lives in `corpus/`, not `pipelines/`

`pipelines/` holds the data-liberation pipelines, and CI adds every
`pipelines/*/pyproject.toml` to the monthly **live** refresh. This corpus is not a
monthly agency-API refresh and must never run live on a schedule, so it sits at the top
level with its own CI job (`.github/workflows/corpus-ci.yml`). It still builds on the
shared [`co_pipeline_core`](../pipelines/_core/README.md) (provenance hashing) and on the
Stage-A URL matcher in [`tools/catalog/`](../tools/catalog/README.md) (`catalog_match`,
the single implementation of the catalog's `match_hosts` rules, #130) through uv path
dependencies, and that CI job reruns when either changes.

## Quickstart

```bash
cd corpus
uv sync --extra dev                       # pinned environment (uv.lock)
<<<<<<< HEAD
=======
uv run pytest -q                          # 75 tests, offline, synthetic fixtures only
>>>>>>> origin/main
uv run python -m cejcorpus.pipeline       # dry-run: schema, dictionary, gate, stage plan
uv sync --extra dev --extra notebooks     # add JupyterLab + papermill for the notebooks
```

Each notebook has a `DRY_RUN = True` parameter cell (papermill-tagged). In dry-run it
runs only offline, write-free cells; the tests execute every notebook that way.

## Layout

| Path | What it holds |
|---|---|
| `notebooks/nb-00` ... `nb-09` | Thin orchestration, one notebook per stage, each with its manual-touchpoint banners (architecture section 13). Committed with outputs cleared. |
| `src/cejcorpus/` | The package: `config`, `schema`, `storage`, `frame`, `retrieve`, `extract`, `dictionary`, `detect`, `archive`, `reliability`, `provenance`, `pipeline`. |
| `schema.sql` | SQLite DDL generated from `schema.py` (a test keeps it in sync). |
| `docs/codebook.md` | The coding instrument (v0.1.0-draft, #34): `citation_type` and `coverage_tier` definitions with criteria and invented examples, the precedence rule, the ~10% double-coding plan, calibration, and adjudication. Pending CEJ review (#32). |
| `docs/detector-validation.md` | Stage-B guardrails, the gold-standard file format, scoring, and the promotion rule (#35). |
| `docs/data-dictionary.md` | Tables, columns, enums, and access tiers, generated from `schema.py`. |
| `config.example.yaml`, `.env.example` | Templates. Copy to `config.yaml` / `.env` (both git-ignored). |
| `data/{original,processed,audit,lookups}/` | Empty. Raw HTML and licensed exports are restricted tier and never committed; journalist seeds are sensitive tier and git-ignored. |
| `tests/` | Offline tests on synthetic fixtures. |

## What works today, and what is a stub

| Works now (pure, synthetic inputs) | Stub |
|---|---|
| `config.load` / `require` / `new_run_id` / `ingest_gate` | R2 storage (M1) |
| `schema` DDL, pandera contracts, data dictionary | Byline discovery, journalist IDs (M2, M3) |
| `storage.connect_sqlite` / `ensure_schema` / `upsert` | Media Cloud, GDELT, sitemaps, Wayback CDX, library exports (M4, M5) |
| `frame.register_outlets` from a curated seed | Text and link extraction |
| `retrieve.canonical_url`, `extract.dedupe_hash` | Keyword alias curation (M6) |
| `dictionary.from_catalog` / `match` (Stage-A rules from the catalog) | Stage-B LLM classification (M7) |
| `detect.url_match` (Stage A) | Save Page Now, CDX lookups |
| Stage-B guardrails: quote-span verification, closed set (`detect.apply_llm_guardrails`, #35) | |
| Krippendorff's alpha, per-coder clearance, the double-coding sample (`reliability`, #34); `frame.coverage_tier` | |
| Detector validation harness + promotion rule (`reliability`, #35; see `docs/detector-validation.md`) | |
| `archive.raw_memento_url` | |
| `provenance.record` / `manifest` | Analysis (M10), publish (M11) |

Register rows M1-M11 are the manual touchpoints in
[`context/architecture.md`](../context/architecture.md) section 13.

## Orchestration

Architecture section 11 specifies notebooks (interactive), papermill (headless replay),
and Prefect (scheduled re-crawl). It does not specify Snakemake, so there is no
`Snakefile`; `python -m cejcorpus.pipeline` is the CI dry-run. Prefect arrives with the
first built retrieval stage.
