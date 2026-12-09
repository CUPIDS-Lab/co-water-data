# AGENTS.md - cejcorpus (journalism corpus scaffold)

Read the repo-root `AGENTS.md` first, then this file, then `context/architecture.md`
and `context/methodology.md`.

## Non-negotiables here

- **Do not ingest news content.** No article text, HTML, library-database export, or
  journalist record enters this directory, a test fixture, or a commit until #32-#36 are
  closed (#83 was dropped from the gate by maintainer decision on 2026-12-09). The package enforces this with `config.ingest_gate`; do not weaken the
  gate, and do not list an issue under `governance.cleared_issues` unless it is closed
  and the clearance is recorded in `docs/reference/decision-log.md`.
- **Synthetic fixtures only.** Use `.example` hosts and invented outlet names. Never put
  a real journalist's name in a fixture, test, notebook, or codebook example.
- **No full text on the public surface.** Publish metadata, short excerpts, and archived
  links only (methodology section 6.1). `articles` holds pointers (`raw_html_key`,
  `text_key`), never text; a test enforces that no table has a text column.
- **The catalog is read-only.** `dictionary.from_catalog` reads
  the newest dated catalog vintage
  (`docs/planning/colorado_environmental_data_sources.<YYYY-MM-DD>.json`); it never edits it.
- **One URL matcher.** Host canonicalization, rule matching, specificity, the umbrella-host
  list and the choice of the newest vintage come from `catalog_match` in `tools/catalog/`
  (path dependency `co-catalog-tools`, #130). Change them there, not in `cejcorpus`;
  `tools/catalog/match_cases.json` holds the URL cases both test suites run.

## Conventions

- Logic in `src/cejcorpus/`; notebooks stay thin and are committed output-free with a
  single papermill `parameters` cell (`DRY_RUN = True`).
- A stub raises `NotImplementedError` via `cejcorpus.stub(register_id, what)`, and a
  stage that ingests calls `config.ingest_gate(cfg, "<module.function>")` first. Mark the
  human touchpoint with `# === STUB:MANUAL-CONFIG|RETRIEVAL|ANALYSIS ===`.
- `schema.py` is the single source of truth. After changing it, regenerate both mirrors:
  `uv run python -m cejcorpus.schema --sql > schema.sql` and
  `uv run python -m cejcorpus.schema --markdown > docs/data-dictionary.md`.
- Every row a stage writes carries `run_id` (`storage.upsert` stamps it).
- Keep the README `N tests` count equal to `grep -rho 'def test_' tests | wc -l`
  (CI checks it).

## Checks

```bash
uv sync --locked --extra dev && uv run pytest -q
uv run python -m cejcorpus.pipeline        # dry-run, exit 0
uvx ruff check src tests
```
