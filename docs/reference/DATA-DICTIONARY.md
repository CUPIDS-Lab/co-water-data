# Data dictionary — Colorado Environmental Data Hub

Documentation is half the work: a dataset without this file is a private spreadsheet. Keep this current and co-located with the data. One entry per dataset/table below; one variable per row within each table.

---

## Dataset: `colorado_environmental_data_sources` (the source catalog)

- **Files (vintages):** each vintage is a separate, never-edited file in `docs/planning/`, named `colorado_environmental_data_sources.<compiled_date>.json`. A second (third, …) vintage compiled on the same day adds a sequence number: `colorado_environmental_data_sources.<compiled_date>.<n>.json` with `n` ≥ 2, and records that label in the container's `vintage` field (1.2+). Sort vintages by `(compiled_date, n)`, not by file name (`catalog_match.latest_catalog_path()` does). **Current: [`colorado_environmental_data_sources.2026-12-09.3.json`](../planning/colorado_environmental_data_sources.2026-12-09.3.json)** (schema 1.2), the third vintage of 2026-12-09; [`colorado_environmental_data_sources.2026-12-09.2.json`](../planning/colorado_environmental_data_sources.2026-12-09.2.json) (schema 1.2) is the second and [`colorado_environmental_data_sources.2026-12-09.json`](../planning/colorado_environmental_data_sources.2026-12-09.json) (schema 1.1) the first. The first vintage, `colorado_environmental_data_sources.json` (compiled 2026-06-17, schema 1.0), keeps its original undated name and is retained unchanged as a dated record; do not cite it for current facts. Code should read the newest dated file (`tools/catalog/catalog_match.py: latest_catalog_path()`), not a hard-coded name.
- **Grain (unit of observation):** one record per **data source** (an authoritative system/portal that publishes Colorado environmental data). `source_count = 61` (56 before vintage 2026-12-09.3).
- **Source / provenance:** hand-compiled discovery audit by the CUPIDS Lab / CEJ team, first **compiled 2026-06-17**; re-verified and extended **2026-12-09** (#75, #42, #86, #4, #2, #92); archive provenance for at-risk federal sources added the same day (vintage 2026-12-09.2, #84); a NOAA NCEI record, the last two `needs_followup` records verified, and four local records added in vintage 2026-12-09.3 (#159, #2, #85). Each source was located and characterized from agency websites; the narrative behind it (with citations and risk analysis) is in `context/source-inventory.md`. Each vintage carries a `changelog` block listing what changed and why.
- **Input license:** the catalog itself is released under this repo's MIT License / open data. Each *source's* own license is recorded per record in `license` (verbatim) and `license_class` (controlled).
- **Sensitivity:** Public — open government/agency metadata. No personal or restricted data.
- **Update cadence:** a new dated vintage whenever sources are re-verified, added or corrected. Treat `enclosure_flag`/`erosion_flag` as **point-in-time** assessments (last reviewed June 2026; the 2026-12-09 vintage changed only the WIND Toolkit erosion note; vintage 2026-12-09.2 re-reviewed the four EPA/EnviroScreen records, which carry `erosion_flag.reviewed`; vintage 2026-12-09.3 added the NOAA NCEI record with a reviewed erosion flag and set new flags on the records it added or narrowed).
- **Validation:** `python3 tools/catalog/validate_catalog.py` checks the newest vintage against this schema; CI (`.github/workflows/catalog-ci.yml`) runs it and the matcher tests on every change.

### Schema versions

| Version | Vintage | Change |
| --- | --- | --- |
| `1.0` | 2026-06-17 | First structured release: 16 fields per source. |
| `1.1` | 2026-12-09 | Additive (no field removed or renamed): `license_class`, `terms_of_use`, `auth`, `auth_note`, `rate_limit`, `limits_url`, `match_hosts`, `match_keywords`; `links.download` declared; container fields `previous_vintage`, `optional_fields`, `changelog`. |
| `1.2` | 2026-12-09.2 | Additive: optional per-source `archive_snapshots`; optional `erosion_flag.reviewed` / `enclosure_flag.reviewed`; container fields `vintage` and `uncatalogued_archive_snapshots`; `previous_vintage` gains `vintage` (#84). Vintage 2026-12-09.3 keeps 1.2 unchanged. |

Bump the minor version for additive changes and the major version for any removal, rename or change of meaning.

### Container fields (top-level object)

| Variable | Type | Description |
| --- | --- | --- |
| `title` | string | Human title of the catalog. |
| `description` | string | One-line description of the catalog's purpose. |
| `compiled_date` | date (`YYYY-MM-DD`) | When this vintage was compiled; matches the date in the file name. |
| `vintage` | string | The vintage label in the file name: `<compiled_date>` or `<compiled_date>.<n>` for the n-th vintage of a day. Absent before 1.2, where it equals `compiled_date`. (1.2+) |
| `previous_vintage` | object | `{file, compiled_date, schema_version}` of the vintage this one supersedes, plus `vintage` from 1.2. (1.1+) |
| `project` | string | Owning project: "CU Environmental Data Hub (CUPIDS / CEJ)". |
| `schema_version` | string | Catalog schema version (`1.2`). |
| `themes` | array | Controlled vocabulary of the 6 themes (see below). There is no `climate` theme; climate sources carry the themes their data serve (NOAA NCEI: `water`, `fire`; decision log 2026-12-09, #159). |
| `tiers` | array | Controlled vocabulary of the 3 provenance tiers (see below). |
| `metadata_fields` | array[string] | Every field name a source record may carry (24 in 1.1, 25 in 1.2), in record order. |
| `optional_fields` | array[string] | The subset of `metadata_fields` a record may omit (`terms_of_use`, `auth_note`, `limits_url`; `archive_snapshots` from 1.2). (1.1+) |
| `flag_legend` | object | Definitions of `enclosure_flag`, `erosion_flag`, `verification_status`, `license_class`, `auth`, `rate_limit`, `match_hosts` (and `archive_snapshots` from 1.2). |
| `data_integrity_caveat` | string | Free-text data-integrity note. In 1.1 it records the NREL → National Laboratory of the Rockies correction (#75); in the 2026-06-17 vintage it wrongly calls that rename spurious. |
| `source_count` | int | Number of records in `sources` (61 in 2026-12-09.3; 56 before). Must equal `len(sources)`. |
| `changelog` | array[object] | One entry per vintage: `{vintage, schema_version, issues, changes}`. (1.1+) |
| `uncatalogued_archive_snapshots` | array[object] | Archive captures of at-risk series that have no source record yet: `{series, agency, note, archive_snapshots}`. In 2026-12-09.2 it held NOAA NCEI Colorado climate series (#84); from 2026-12-09.3 it is empty, because those captures moved to `water-fed-noaa-ncei` (#159). (1.2+) |
| `sources` | array[object] | The source records; schema below. |

### Variables (one `sources[]` record — the analytic grain)

| Variable | Type | Units / vocab | Allowed values / range | Description | Missingness |
| --- | --- | --- | --- | --- | --- |
| `id` | string (slug) | — | unique kebab slug, e.g. `water-fed-usgs-nwis` | Stable primary key. Convention: `<theme>-<tier>-<agency/system>`. Never renamed across vintages. | never null; unique |
| `name` | string | — | free text | Official source/system name. | never null |
| `agency` | string | — | free text | Owning agency/organization (with former names where it was renamed). | never null |
| `tier` | string (enum) | provenance | `federal` · `state` · `local_regional` | Government level that publishes the data. | never null |
| `themes` | array[string] (enum) | theme | subset of the 6 themes | Environmental theme(s) the source covers; ≥1. | never empty |
| `granularity` | string | — | free text | Spatial/observational grain (e.g. "Point/station", "Census block group"). | rarely empty |
| `temporal_coverage` | string | — | free text | Period of record (e.g. "1984-present; annual"). | rarely empty |
| `access_method` | array[string] | — | free text | How to get the data (API, bulk download, web map, records request…). | ≥1 typical |
| `formats` | array[string] | — | free text | Distribution formats (CSV, JSON, GeoTIFF, shapefile, PDF…). | ≥1 typical |
| `license` | string | — | free text | The source's own license or terms, as stated (kept verbatim for provenance). | never null |
| `license_class` | string (enum) | license | see *Controlled vocabularies* | Controlled mapping of `license`. **Treat `verify` as restricted until confirmed.** (1.1+) | never null |
| `terms_of_use` | object | — | `{url, retrieved, note}` | The publisher's terms page, the date it was read (`YYYY-MM-DD`), and what it requires. Recorded where the terms impose a duty on redistributors (e.g. the State disclaimer for `water-state-cdss-dwr`, #92). (1.1+) | optional |
| `update_cadence` | string | — | free text | Refresh frequency (real-time, daily, annual, static…). | rarely empty |
| `auth` | string (enum) | access | see *Controlled vocabularies* | What a user needs to get the data programmatically or at all. (1.1+) | never null |
| `auth_note` | string | — | free text | Detail where `auth` alone misleads (e.g. a key is optional but needed in practice; web pages are open but the API needs a key). (1.1+) | optional |
| `rate_limit` | string \| null | — | free text | Published request limits, in plain words. `null` = the publisher documents none (not "unlimited"). (1.1+) | null where none published |
| `limits_url` | string (URL) | — | `https://…` | The official page that states the auth/rate-limit facts. (1.1+) | optional; present for every API with published limits |
| `links` | object | URLs | see sub-fields | Canonical URLs for the source (see "Nested: `links`"). | object always present; `landing_page` required in 1.1 |
| `match_hosts` | array[string] | host rules | see *Matching rules* | Hosts and host+path prefixes that identify a citation of this source (Stage A, #4). Include legacy and renamed hosts that older articles cite. (1.1+) | never empty |
| `match_keywords` | array[string] | — | free text | Agency, system and dataset names and acronyms for the prose detector (Stage B candidate generation). Case-sensitive acronyms are kept as written. (1.1+) | never empty |
| `enclosure_flag` | object | — | `{status, note}` | Is the data privatized/paywalled/login-gated/vendor-mediated? | always present |
| `erosion_flag` | object | — | `{status, note}` (+ `reviewed` 1.2+) | Is the data at risk of removal/decommission/degradation? | always present |
| `archive_snapshots` | array[object] | — | see *Nested objects* | Internet Archive Wayback captures of this source's pages and Colorado extracts, recorded when the source is at risk (#84). (1.2+) | optional; absent = none recorded |
| `verification_status` | string (enum) | — | `verified` · `needs_followup` | Whether the record's URLs/access were confirmed live. | never null |
| `verification_note` | string | — | free text | What was checked and when, or what still needs checking. | may be empty when verified |

### Nested objects

**`links`** — `landing_page` (string URL), `documentation` (string URL), `api` (string URL), `download` (string URL: a bulk-download page or data hub), `notes_url` (string URL: a related page). All `https://`. `landing_page` is required from 1.1; the others are optional, and absent keys mean "no such URL recorded" (not "no such resource exists").

**`enclosure_flag` / `erosion_flag`** — each is `{ "status": <value>, "note": <string> }`, plus an optional `"reviewed": <YYYY-MM-DD>` (1.2+) on a flag re-assessed after June 2026.

**`archive_snapshots[]`** (1.2+) — one Wayback capture per entry:
`{ "url": <the page or extract captured>, "archive_url": "https://web.archive.org/web/<YYYYMMDDhhmmss>/<url>", "captured": <UTC timestamp, YYYY-MM-DDThh:mm:ssZ, equal to the archive_url timestamp>, "role": <baseline | pre_removal | latest>, "method": <existing_capture | save_page_now>, "checked": <YYYY-MM-DD> }`.
`baseline` is the last capture before 2025-01-20 (the End-of-Term 2024 crawl window; End-of-Term captures are served through the Wayback Machine, and the availability API does not say which crawl made a capture). `pre_removal` is the last capture before a page was taken down. `latest` is the newest capture when `checked`. `existing_capture` means the capture was found with the Wayback availability API (`https://archive.org/wayback/available?url=…&timestamp=…`); `save_page_now` means this project submitted it.

**`terms_of_use`** — `{ "url": <https URL>, "retrieved": <YYYY-MM-DD>, "note": <string> }`.

### Matching rules (`match_hosts`)

- Entries are lowercase, with no scheme, no leading `www.`, no query and no trailing `/`.
- A **bare host** (`waterdata.usgs.gov`) matches that host and any subdomain of it.
- A **host + path** (`epa.gov/aqs`) matches that exact host (after stripping `www.`) and a path prefix that ends at a `/` boundary. Paths compare lowercase.
- Hosts shared by many unrelated datasets (`epa.gov`, `usgs.gov`, `colorado.gov`, `state.co.us`, the parent `arcgis.com` hub domains, `data.gov`, platform hosts such as `apps.usgs.gov` and `registry.opendata.aws`, county government hosts, …) may appear only with a path. The list is `UMBRELLA_HOSTS` in `tools/catalog/catalog_match.py`.
- The most specific matching rule wins: a path rule beats a host rule; a longer path beats a shorter one; a host with more labels beats one with fewer (so `midcdmz.nlr.gov` → `wind-local-met-towers` beats `nlr.gov` → `wind-fed-nrel-wtk`). When several sources share the winning rule (e.g. `eia.gov` for `wind-fed-eia` and `minerals-fed-eia-coal-og`), the matcher returns all of them and the prose stage decides.
- Renamed agencies keep both names: COGCC→ECMC (`cogcc.state.co.us`, `ecmc.colorado.gov`), GeoMAC→NIFC, NREL→NLR (`nrel.gov`, `nlr.gov`, #75), and the retiring `waterservices.usgs.gov` (#74).
- `match_keywords` are candidates only; a keyword hit is never a citation by itself (Stage B confirms it).
- **One implementation.** These rules are implemented once, in `tools/catalog/catalog_match.py`. The corpus pipeline's `cejcorpus.dictionary` imports it (path dependency `co-catalog-tools`) rather than keeping its own copy (#130). The 49 known-good and known-bad URLs in `tools/catalog/match_cases.json` run in both `catalog-ci` and `corpus-ci`.

### Controlled vocabularies

- **`themes`** (6): `water`, `fire`, `wind`, `minerals`, `pollution`, `land_use`.
- **`tiers`** (3): `federal`, `state`, `local_regional`.
- **`enclosure_flag.status`** (3): `no`, `partial`, `yes`.
- **`erosion_flag.status`** (3): `no`, `partial`, `yes`.
- **`verification_status`** (2): `verified`, `needs_followup`.
- **`license_class`** (6): `public-domain` (U.S. federal works and explicit public-domain dedications) · `cc0` · `cc-by` (any version; the version is in `license`) · `terms-of-use` (public access under the publisher's own stated terms or disclaimer, which may impose duties such as a verbatim disclaimer; not an open license) · `restricted` (access withheld, paid, or use-limited) · `verify` (no license or terms found yet; **treat as restricted**).
- **`auth`** (5): `none` · `optional_key` (works anonymously; a free key or token raises limits) · `required_key` (the API refuses requests without a key) · `account` (sign-in to a web application, no API key) · `request_only` (data only through a records or data request).

### Distribution (current vintage, 2026-12-09.3)

- **By tier:** federal 26 · state 15 · local_regional 20.
- **By theme** (sources may carry >1 theme): land_use 25 · water 17 · pollution 13 · fire 10 · minerals 10 · wind 6. Local/regional cells: land_use 11 · water 4 · wind 3 · fire 2 · minerals 2 · pollution 2.
- **Verification:** verified 61 · needs_followup 0 (2026-12-09.2: 54 · 2; 2026-06-17: 47 · 9).
- **`license_class`:** public-domain 23 · verify 21 · terms-of-use 9 · cc-by 4 · restricted 3 · cc0 1.
- **`auth`:** none 50 · optional_key 5 · required_key 4 · account 1 · request_only 1. `rate_limit` is published for 10 sources.
- **`archive_snapshots`:** 41 Wayback captures on 5 records; `uncatalogued_archive_snapshots` is empty.

### Derived variables

`match_hosts` and `match_keywords` are curated in the catalog (1.1+). The corpus pipeline's `source_dictionary.json` (nb-04, `context/architecture.md`) is built from them with `cejcorpus.dictionary`, which uses the rules in `tools/catalog/catalog_match.py` (see *Matching rules*).

### Known issues & caveats

- **NREL is now the National Laboratory of the Rockies (`nlr.gov`).** DOE renamed NREL on 2025-12-01 ([announcement](https://www.energy.gov/eere/articles/energy-department-renames-nrel-national-lab-rockies)). The 2026-06-17 vintage's `data_integrity_caveat` and `wind-fed-nrel-wtk` notes call the rename "spurious"; they are wrong and are corrected in the 2026-12-09 vintage (#75). `nrel.gov` and `nlr.gov` are two valid hosts for the same lab.
- **No source is `needs_followup` in 2026-12-09.3.** The last two were verified by narrowing them to what was confirmed (#2): `wind-local-met-towers` now describes the NLR Flatirons M2 tower and the NSF NCAR weather stations and EOL archive; `minerals-local-county-gis` now describes Weld County's oil and gas location assessments (WOGLA). Their ids are unchanged, so a citation coded against them in an older vintage may refer to the broader record. Keep filtering on `verification_status == "verified"` for anything load-bearing; new records can arrive as `needs_followup`.
- **21 sources are `license_class: verify`.** Most are state and local portals that say "public" without naming a license or terms. Treat them as restricted until the publisher's terms are found.
- **Some colorado.gov and county sites refuse automated clients** (HTTP 403 from bot protection, e.g. `dwr.colorado.gov`, `cdphe.colorado.gov`, `larimer.gov`). A 403 from a script is not a dead link; check in a browser before marking a source dead.
- **Flags are point-in-time.** `enclosure_flag` and `erosion_flag` reflect the federal/state data landscape as of **June 2026** (active 2025-2026 removals: EPA EJScreen removed Feb 2025; GHGRP proposed for near-elimination; USGS WaterServices to be decommissioned 2027-02-22). Re-assess on each vintage; snapshot at-risk sources to the Wayback / End-of-Term archive when a removal banner or 404 appears. Vintage 2026-12-09.2 records 38 existing Wayback captures for EPA Envirofacts/TRI/GHGRP, ECHO, EJScreen (and its PEDP reconstruction), the CEJST input to EnviroScreen, EnviroScreen and NOAA NCEI Colorado climate series (#84). Four Colorado extracts had no capture and were not submitted, because Save Page Now could not be reached from the compiling environment: the TRI basic data file `2023_CO`, the GHGRP `pub_dim_facility` rows for CO, and the NCEI Climate at a Glance Colorado temperature and precipitation CSVs. Vintage 2026-12-09.3 gives NOAA NCEI a source record (`water-fed-noaa-ncei`, #159) and moves its captures there from `uncatalogued_archive_snapshots`, with three more (Climate at a Glance baseline and latest; the Billion-Dollar Disasters archive page). The two NCEI Colorado CSVs still have no capture.
- **61 structured vs. ~70 discussed.** `context/source-inventory.md` discusses ~70 sources in prose; 61 are structured in this JSON. Vintage 2026-12-09.3 triaged the rest (#85; decision log 2026-12-09): Douglas, Garfield, Mesa and Weld County records added; Adams, Arapahoe and Pueblo County portals, watershed coalitions, further conservancy districts and the CU Niwot Ridge LTER stations deferred with reasons; tribal data deferred until the tribes are consulted (CARE principles). Note EnviroScreen explicitly excludes tribal-jurisdiction areas.
- **What this data supports.** The catalog supports *description and comparison* (coverage by theme/tier, enclosure/erosion risk) well; it is a curated discovery inventory, **not** an exhaustive census and not a basis for prediction.
