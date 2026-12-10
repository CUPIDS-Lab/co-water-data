---
# Versioning
version: "1.0"
status: final
created: 2026-12-09
updated: 2026-12-09
# Provenance
title: "GHCN-Daily cross-check of the climate-stations pipeline"
doc_type: audit
project: "Colorado Environmental Data Hub"
repository: "CUPIDS-Lab/co-water-data"
audited_ref: "origin/main @ 9bbdb89 + the #81 branch (live CDSS pull of 2026-12-09)"
author: "Claude (Opus 5.5 · claude-opus-5-5)"
generated_by: "Claude Code session"
basis: "Issue #81: an independent cross-check for climate-stations. Compares CDSS climate series with NOAA GHCN-Daily for the 24 seed stations that have a GHCN-Daily id."
related:
  - pipelines/climate-stations/scripts/ghcn_crosscheck.py
  - pipelines/climate-stations/data/lookups/qa_flags.csv
  - docs/audits/qa/2026-06-23-pipelines-qa.md
tags: [audit, quality, climate-stations, ghcn, cross-check]
---

# GHCN-Daily cross-check — climate-stations (2026-12-09)

## What was checked

The climate-stations pipeline was single-source. This audit compares each CDSS series with the same station's NOAA GHCN-Daily series, day by day, for the seed stations that have a GHCN-Daily id: 8 NOAA, 8 CoCoRaHS, and 6 NRCS SNOTEL stations (the two NRCS snow courses and the CoAgMet/NCWCD networks are not in GHCN-Daily). CDSS `Precip`, `SnowSWE` and `MaxTemp` were pulled live on 2026-12-09 (`--meas-types Precip,SnowSWE,MaxTemp`); GHCN-Daily came from the NCEI Access Data Service (standard units, with flags) for 2016-01-01 onward. Agreement means the same value within 0.005 in (0.5 °F for temperature). Reproduce with `uv run python scripts/ghcn_crosscheck.py` after a live pull.

**Read the result as a fidelity check, not an independent measurement.** CDSS gets these rows from GHCN-Daily (or, for SNOTEL SWE, from NRCS), so agreement shows CDSS copied them intact; it does not show the gauge was right.

## Findings

1. **Precipitation is copied intact.** 100% of 36,142 shared days agree for NOAA and CoCoRaHS stations, and 99.97% of 21,237 for SNOTEL precipitation (the few misses are single days).
2. **SNOTEL SWE is shifted one day in CDSS.** On the same date only 62–79% of days agree, but after moving CDSS back one day 98.9–100% agree on all six SNOTEL stations. This matches the AWDB comparison in #80: CDSS SWE on day *d* is the NRCS value for *d − 1*. Use the snowpack pipeline (or shift the date) for SNOTEL SWE.
3. **SNOTEL maximum temperature does not match current GHCN-Daily.** Only 46–51% of days agree on five stations (93% at Apishapa, whose CDSS record starts in 2021). Differences are whole degrees, −2 to +4 °F, mean +0.5 °F. The cause is not established; candidates are a later GHCN-Daily revision of SNOTEL temperatures or the documented SNOTEL extended-range sensor adjustment. Treat CDSS SNOTEL temperatures with the caveat in `concepts.yaml` and do not mix them with GHCN-Daily values. NOAA ASOS maximum temperatures agree on 98–100% of days.
4. **CDSS carries GHCN-Daily flags only partly.** For NOAA-provided rows, `flagA`–`flagD` are GHCN-Daily's measurement, quality and source flags and observation time, in that order (100% position-by-position match on ten stations: five in the CoCoRaHS network and five NOAA-network stations with CoCoRaHS ids). But CDSS drops the observation time on most ASOS rows (Goodland precipitation: 0% flag match, chiefly from the missing `2400`; Hayden: 16%), drops all flags on SNOTEL rows (GHCN-Daily marks them source `T`), and is missing flags for parts of some records (10–42% match on four stations). **An empty CDSS flag does not mean GHCN-Daily had none.** The flag dictionary is `pipelines/climate-stations/data/lookups/qa_flags.csv`.

## Results

| network | variable | series | shared days | agree |
|---|---|--:|--:|--:|
| CoCoRaHS | precip_in | 8 | 21,877 | 100.00% |
| NOAA | precip_in | 8 | 14,265 | 100.00% |
| NOAA | temp_max_f | 2 | 7,015 | 99.17% |
| NRCS | precip_in | 6 | 21,237 | 99.97% |
| NRCS | swe_in | 6 | 4,385 | 71.15% |
| NRCS | temp_max_f | 6 | 21,182 | 51.92% |

Per series:

| site_id | network | GHCN id | variable | shared days | agree | agree, CDSS date − 1 | flag rows | flags agree |
|---|---|---|---|--:|--:|--:|--:|--:|
| 4034 | CoCoRaHS | US1COLP0026 | precip_in | 3,777 | 100.00% | 70.24% | 3,777 | 100.00% |
| 4048 | CoCoRaHS | US1COBA0009 | precip_in | 3,797 | 100.00% | 80.53% | 3,797 | 100.00% |
| 4120 | CoCoRaHS | US1COCS0011 | precip_in | 671 | 100.00% | 56.06% | 671 | 10.43% |
| 4279 | CoCoRaHS | US1COOR0013 | precip_in | 3,737 | 100.00% | 61.97% | 3,737 | 100.00% |
| 4473 | CoCoRaHS | US1COCH0031 | precip_in | 3,879 | 100.00% | 71.45% | 3,879 | 100.00% |
| 4596 | CoCoRaHS | US1COME0064 | precip_in | 3,332 | 100.00% | 69.00% | 3,332 | 100.00% |
| 5302 | CoCoRaHS | US1CORB0018 | precip_in | 771 | 100.00% | 3.43% | 771 | 39.69% |
| 5647 | CoCoRaHS | US1COWE0303 | precip_in | 1,913 | 100.00% | 69.39% | 1,913 | 30.63% |
| 10064 | NOAA | US1COEL0099 | precip_in | 1,971 | 100.00% | 74.18% | 1,971 | 100.00% |
| 10066 | NOAA | US1COAM0037 | precip_in | 164 | 100.00% | 3.57% | 164 | 100.00% |
| 10073 | NOAA | US1COEG0057 | precip_in | 1,260 | 100.00% | 57.59% | 1,260 | 100.00% |
| 10075 | NOAA | US1COPU0135 | precip_in | 412 | 100.00% | 0.78% | 412 | 42.23% |
| 10081 | NOAA | US1COMT0058 | precip_in | 1,637 | 100.00% | 71.08% | 1,637 | 100.00% |
| 10083 | NOAA | US1COLP0117 | precip_in | 1,931 | 100.00% | 63.37% | 1,931 | 100.00% |
| 11453 | NOAA | USW00094025 | precip_in | 2,985 | 100.00% | 62.05% | 2,985 | 16.08% |
| 11453 | NOAA | USW00094025 | temp_max_f | 3,113 | 98.14% | 8.05% | 3,113 | 16.03% |
| 3029 | NOAA | USW00023065 | precip_in | 3,905 | 100.00% | 66.49% | 3,905 | 0.00% |
| 3029 | NOAA | USW00023065 | temp_max_f | 3,902 | 100.00% | 4.79% | 3,902 | 16.27% |
| 10419 | NRCS | USS0005M07S | precip_in | 1,711 | 100.00% | 64.56% | 1,711 | 0.00% |
| 10419 | NRCS | USS0005M07S | swe_in | 731 | 78.93% | 100.00% | 731 | 0.00% |
| 10419 | NRCS | USS0005M07S | temp_max_f | 1,708 | 93.09% | 7.57% | 1,708 | 0.00% |
| 10420 | NRCS | USS0006J08S | precip_in | 3,934 | 99.97% | 53.27% | 3,934 | 0.00% |
| 10420 | NRCS | USS0006J08S | swe_in | 731 | 62.11% | 100.00% | 731 | 0.00% |
| 10420 | NRCS | USS0006J08S | temp_max_f | 3,895 | 49.04% | 6.66% | 3,895 | 0.00% |
| 10424 | NRCS | USS0007J03S | precip_in | 3,908 | 99.97% | 57.61% | 3,908 | 0.00% |
| 10424 | NRCS | USS0007J03S | swe_in | 731 | 76.61% | 100.00% | 731 | 0.00% |
| 10424 | NRCS | USS0007J03S | temp_max_f | 3,900 | 46.23% | 6.88% | 3,900 | 0.00% |
| 10425 | NRCS | USS0007M32S | precip_in | 3,904 | 99.95% | 56.06% | 3,904 | 0.00% |
| 10425 | NRCS | USS0007M32S | swe_in | 731 | 69.77% | 98.91% | 731 | 0.00% |
| 10425 | NRCS | USS0007M32S | temp_max_f | 3,904 | 50.05% | 8.18% | 3,904 | 0.00% |
| 10433 | NRCS | USS0008M12S | precip_in | 3,874 | 99.95% | 55.17% | 3,874 | 0.00% |
| 10433 | NRCS | USS0008M12S | swe_in | 730 | 68.22% | 99.73% | 730 | 0.00% |
| 10433 | NRCS | USS0008M12S | temp_max_f | 3,871 | 48.90% | 8.28% | 3,871 | 0.00% |
| 10442 | NRCS | USS0006L11S | precip_in | 3,906 | 100.00% | 60.49% | 3,906 | 0.00% |
| 10442 | NRCS | USS0006L11S | swe_in | 731 | 71.27% | 100.00% | 731 | 0.00% |
| 10442 | NRCS | USS0006L11S | temp_max_f | 3,904 | 47.31% | 8.08% | 3,904 | 0.00% |
