# tools/catalog

Standard-library helpers for the curated source catalog
(`docs/planning/colorado_environmental_data_sources.<YYYY-MM-DD>.json`; schema in
[`docs/reference/DATA-DICTIONARY.md`](../../docs/reference/DATA-DICTIONARY.md)).

- `catalog_match.py`: the Stage-A URL matcher (#4). `Matcher()(url)` returns the
  source ids whose most specific `match_hosts` rule matches the URL. It always
  reads the newest dated vintage in `docs/planning/`.
- `validate_catalog.py`: checks a vintage against the schema (required fields,
  controlled vocabularies, https links, canonical `match_hosts`, no bare umbrella
  host such as `epa.gov`, every link resolves to a source).
- `test_catalog.py`: known-good and known-bad URLs plus validator checks.

```bash
python3 tools/catalog/validate_catalog.py          # newest vintage
python3 -m unittest discover -s tools/catalog      # 15 tests
```

CI runs both (`.github/workflows/catalog-ci.yml`).
