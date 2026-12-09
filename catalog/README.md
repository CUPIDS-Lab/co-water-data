# catalog

The curated source catalog and its standard-library helpers. Each dated vintage is one
never-edited file in [`vintages/`](vintages/)
(`colorado_environmental_data_sources.<YYYY-MM-DD>.json`; schema in
[`docs/reference/DATA-DICTIONARY.md`](../docs/reference/DATA-DICTIONARY.md)). A new vintage
is a new file; moving the files here from `docs/planning/` (#184) changed no bytes.

- `catalog_match.py`: the Stage-A URL matcher (#4) and `latest_catalog_path()`, which picks
  the newest vintage by `(compiled_date, n)` (same-day vintages are `<date>.<n>.json`, #84). `Matcher()(url)` returns the
  source ids whose most specific `match_hosts` rule matches the URL. It always
  reads the newest dated vintage in `vintages/`.
- `validate_catalog.py`: checks a vintage against the schema (required fields,
  controlled vocabularies, https links, canonical `match_hosts`, well-formed
  `archive_snapshots` (Wayback URL timestamp = `captured`), no bare umbrella
  host such as `epa.gov`, every link resolves to a source).
- `test_catalog.py`: the known-good and known-bad URLs plus validator checks.
- `match_cases.json`: the 24 known-good and known-bad URLs that this directory's
  tests run.

`catalog_match` is the only implementation of the matching rules (#130). A change to
the rules goes here; `catalog-ci` reruns on it.

```bash
python3 catalog/validate_catalog.py          # newest vintage
python3 -m unittest discover -s catalog      # 20 tests
```

CI runs both (`.github/workflows/catalog-ci.yml`). Keep the module standard-library
only: `catalog-ci` installs nothing.
