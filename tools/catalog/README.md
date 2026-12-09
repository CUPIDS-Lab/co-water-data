# tools/catalog

Standard-library helpers for the curated source catalog
(`docs/planning/colorado_environmental_data_sources.<YYYY-MM-DD>.json`; schema in
[`docs/reference/DATA-DICTIONARY.md`](../../docs/reference/DATA-DICTIONARY.md)).

- `catalog_match.py`: the Stage-A URL matcher (#4) and `latest_catalog_path()`, which picks
  the newest vintage by `(compiled_date, n)` (same-day vintages are `<date>.<n>.json`, #84). `Matcher()(url)` returns the
  source ids whose most specific `match_hosts` rule matches the URL. It always
  reads the newest dated vintage in `docs/planning/`.
- `validate_catalog.py`: checks a vintage against the schema (required fields,
  controlled vocabularies, https links, canonical `match_hosts`, well-formed
  `archive_snapshots` (Wayback URL timestamp = `captured`), no bare umbrella
  host such as `epa.gov`, every link resolves to a source).
- `test_catalog.py`: the known-good and known-bad URLs plus validator checks.
- `match_cases.json`: the 49 known-good and known-bad citation URLs. Both this
  directory's tests and the corpus tests (`corpus/tests/test_dictionary.py`) run them.
- `pyproject.toml`: packaging only (`co-catalog-tools`, no dependencies), so the
  corpus pipeline can install `catalog_match` as a uv path dependency.

`catalog_match` is the only implementation of the matching rules (#130).
`cejcorpus.dictionary` (`corpus/`) imports `Rule`, `match_url`, `split_url`,
`UMBRELLA_HOSTS` and `latest_catalog_path` from it and adds only the corpus-side
work (rules from `links.*` for catalogs without `match_hosts`, keyword aliases, the
`data_sources` rows). A change to the rules goes here; both `catalog-ci` and
`corpus-ci` rerun on it.

```bash
python3 tools/catalog/validate_catalog.py          # newest vintage
python3 -m unittest discover -s tools/catalog      # 18 tests
```

CI runs both (`.github/workflows/catalog-ci.yml`). Keep the module standard-library
only: `catalog-ci` installs nothing.
