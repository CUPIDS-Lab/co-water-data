# Codebook: Colorado environmental journalism corpus

**Version:** 0.1.0-draft
**Date:** 2026-12-09
**Status:** DRAFT. Not yet reviewed by the CEJ subject-matter contact
([#32](https://github.com/CUPIDS-Lab/co-water-data/issues/32)) and not yet calibrated by
human coders ([#34](https://github.com/CUPIDS-Lab/co-water-data/issues/34)). Do not
code live data with it. Questions for that review are listed in Part F.

This codebook turns `context/methodology.md` sections 1.1-1.4 and 4.2 into rules a
coder can apply the same way every time. It defines the six `citation_type` values and
the three `coverage_tier` values, sets the coding procedure, and documents the
double-coding plan, the reliability check, and adjudication.

**All examples are invented.** Outlets are fictional ("the Example Gazette", "Example
Public Radio"), quotes are written for this document, and no real journalist is named.
Source IDs are real entries in the source catalog
(`docs/planning/colorado_environmental_data_sources.2026-12-09.2.json`).

**Versioning.** `MAJOR.MINOR.PATCH`. MAJOR: a definition changes meaning (codes already
assigned under it must be reviewed). MINOR: a new rule, edge case, or example that does
not change existing codes. PATCH: wording. Every `coding` row records the
`codebook_version` the coder used. Changes follow Part E and are listed in Part G.

---

## Part A. Unit and procedure

### A.1 The unit of coding

The unit is one **(article x catalog source)** pair. For each article, a coder decides
which catalog sources it cites as data and, for each, one `citation_type`.

- **Closed set.** Only sources in the catalog (its newest vintage) can be coded. If an article cites data from
  a source that is not in the catalog, do not invent a code; write the source in `notes`
  so the catalog maintainers can consider it.
- **One row per pair.** If an article cites the same source several times, code it once,
  using the precedence rule in A.4.
- **An article that cites no catalog source** gets one row with a blank `source_id` and
  blank `citation_type`. This records that the article was coded. Leaving it out would
  make it look uncoded.

### A.2 What counts as "data"

Data is information drawn from a dataset, monitoring network, registry, or database:
measurements (streamflow, snow water equivalent, ozone), counts and rates (wells,
violations, acres burned), record-level facts (a permit, an inspection result, a
reported release), and scores or rankings computed from such records (an EnviroScreen
score).

Not data, for this codebook: a policy, a rule, or an enforcement decision as such; a
statement by an official; a press release that contains no figures; a general
description of what an agency does; a map or photo used only as illustration with no
data attributed.

### A.3 Coding steps

1. Read the article body only. Ignore navigation, "related stories" modules, footers,
   ads, newsletter sign-ups, and author bios.
2. List candidates: every link to a catalog host, every chart or map with a source
   credit, and every mention of a catalog agency or dataset (the `match_keywords` list
   for each source helps).
3. For each candidate, decide whether it refers to data (A.2) and, if so, which type
   (Part B). Use the precedence rule (A.4) when several apply.
4. Record for each coded pair: `source_id`, `citation_type`, `data_origin`,
   `is_secondary`, and evidence: the cited URL, or a short verbatim excerpt (one or two
   sentences at most) in `notes`. Evidence excerpts are restricted tier and are never
   published in full.
5. If no catalog source is cited, record the blank row (A.1).
6. Record `round` and `codebook_version` on every row. Use your pseudonymous coder ID,
   never your name.

### A.4 Precedence when several types apply to one pair

Code the single strongest type that applies, in this order:

1. `direct_link_data`
2. `embedded_viz`
3. `named_attribution`
4. `foia_records`
5. `secondary_citation`
6. `agency_mention_ambiguous`, only if none of the above applies

`attribution_strength` is not a judgment: it is the position of the type in the
methodology's list (1 = `direct_link_data` ... 4 = `agency_mention_ambiguous`,
5 = `foia_records`, 6 = `secondary_citation`) and is filled in automatically.

### A.5 Related fields

- **`data_origin`**: `published_portal` when the cited data is available from the
  source's public portal or publication; `primary_records` for `foia_records`;
  `unclear` when the article does not say how the data was obtained.
- **`is_secondary`**: 1 only for `secondary_citation`. Otherwise 0.

---

## Part B. `citation_type`

### `direct_link_data`

**Definition.** The article body contains a hyperlink to a page that serves the source's
data: a portal, dataset, query result, station or facility page, data download, or the
data documentation page of a catalog source.

**Include when**
- The link resolves to a host or path the source dictionary assigns to the source
  (`match_hosts`), and the linked page serves data, not only news or policy.
- The link sits in the article body, including in a caption or "about the data" note at
  the end of the article.

**Exclude when**
- The link goes to the agency's press release, news page, or a general "about us" page:
  code `named_attribution` if the prose attributes figures to the source, otherwise
  `agency_mention_ambiguous` or nothing.
- The link appears only in site chrome (header, footer, sidebar, related-links module).
- The link points to another outlet's story about the data: `secondary_citation`.

**Example 1.** "Flows at the gauge below the dam fell to 38% of the 30-year median this
week, according to [U.S. Geological Survey data](https://waterdata.usgs.gov/monitoring-location/...)."
Code: `water-fed-usgs-nwis`, `direct_link_data`, `data_origin = published_portal`.
Why: the link goes to a station data page on a catalog host.

**Example 2.** "The refinery has been in significant noncompliance in 9 of the last 12
quarters, [federal enforcement records show](https://echo.epa.gov/detailed-facility-report?...)."
Code: `pollution-fed-epa-echo`, `direct_link_data`. Why: the link goes to the facility's
ECHO report, which is the data.

**Example 3 (not this type).** "The EPA [announced a settlement](https://www.epa.gov/newsreleases/...)
with the refinery on Tuesday." Not `direct_link_data`: the link is a press release and
no data is attributed. Code nothing for EPA ECHO unless other evidence appears.

### `embedded_viz`

**Definition.** The article embeds a chart, map, or table (Datawrapper, Flourish, an
ArcGIS map, an iframe, or a static graphic) whose credit line attributes the underlying
data to a catalog source.

**Include when**
- The graphic has a visible source or "Data:" credit that names the catalog source,
  agency, or dataset.
- The graphic is part of the article (not an ad or a promoted module).

**Exclude when**
- The graphic has no data credit, or credits only the outlet ("Graphic: Example
  Gazette"): code nothing for the graphic; check the prose.
- The graphic is a photo or an illustrative map with no data.
- The credit names a source outside the catalog: note it, do not code.

**Example 1.** A line chart titled "Snowpack in the Upper Example Basin" with the credit
"Source: NRCS SNOTEL. Chart: Example Gazette." Code: `water-fed-nrcs-snotel`,
`embedded_viz`, `data_origin = published_portal`.

**Example 2.** An embedded map of wildfire perimeters credited "Data: National
Interagency Fire Center." Code: `fire-fed-nifc-wfigs`, `embedded_viz`.

**Example 3 (precedence).** The same SNOTEL chart appears, and the caption also links to
the SNOTEL site page. Code `direct_link_data` (A.4), not `embedded_viz`.

### `named_attribution`

**Definition.** The prose attributes specific data to a catalog source by name (agency,
program, or dataset) without a link to the data.

**Include when**
- A figure, measurement, count, or record is attributed to the source: "according to
  state well records", "Toxics Release Inventory figures show".
- The named entity is identifiable as one catalog source.

**Exclude when**
- The agency is named but no data is attributed to it (a spokesperson, a decision, a
  plan): `agency_mention_ambiguous`.
- The reporter attributes the data to another outlet: `secondary_citation`.
- The name fits two or more catalog sources equally well: code `agency_mention_ambiguous`
  for the best candidate and flag it in `notes` for adjudication.

**Example 1.** "The plant reported releasing 41,000 pounds of ammonia in 2023, according
to the EPA's Toxics Release Inventory." Code: `pollution-fed-epa-envirofacts-tri`,
`named_attribution`, `data_origin = published_portal`.

**Example 2.** "Statewide snowpack stood at 74% of normal on April 1, Natural Resources
Conservation Service measurements show." Code: `water-fed-nrcs-snotel`,
`named_attribution`.

**Example 3 (not this type).** "Officials at the Natural Resources Conservation Service
said the agency would expand its snow survey." No data is attributed:
`agency_mention_ambiguous`.

### `agency_mention_ambiguous`

**Definition.** A catalog agency or program is named, but it is unclear whether the
article draws on its data, as opposed to quoting a person, reporting an action, or
describing the agency. This is a holding code: it is never counted as a data citation
without adjudication (methodology 1.4, 4.1), and the detector never promotes it.

**Include when**
- The reference could plausibly be to data, but the text does not say so.
- None of the other five types applies to the pair.

**Exclude when**
- The text clearly attributes data: use the matching type.
- The text clearly does not involve data (a quote from a spokesperson about a hiring
  freeze, a lawsuit against the agency): code nothing for that pair.

**Example 1.** "The U.S. Geological Survey has tracked the river's flow for more than a
century." Code: `water-fed-usgs-nwis`, `agency_mention_ambiguous`. Why: it describes the
monitoring record but cites no figure from it.

**Example 2.** "The state's oil and gas commission says the operator's wells are in
compliance." Code: `minerals-state-ecmc-cogis`, `agency_mention_ambiguous`. Why: it may
rest on inspection records or may be a statement; adjudicate.

**Example 3 (not this type).** "A spokesperson for the EPA declined to comment." Code
nothing: no data is involved.

### `foia_records`

**Definition.** The reporter cites records or a dataset they obtained themselves (an
open-records or FOIA request, a records download prepared for them, a dataset handed to
the newsroom) rather than a published portal. Code it against the catalog source whose
agency and data the records come from.

**Include when**
- The text says the records were obtained, requested, or provided: "records obtained by
  Example Public Radio", "data the newsroom requested under the Colorado Open Records
  Act".
- The records match a catalog source's agency and data domain (for example, well
  inspection records from the state oil and gas agency).

**Exclude when**
- The data is linked or available on the portal and the article cites the portal:
  `direct_link_data` or `named_attribution` (A.4).
- The records come from an agency with no catalog source (a county court, a private
  company): note them, do not code.

**Example 1.** "Inspection reports obtained by Example Public Radio through an
open-records request show the operator missed three required inspections in 2023." Code:
`minerals-state-ecmc-cogis`, `foia_records`, `data_origin = primary_records`.

**Example 2.** "A spreadsheet of diversion records the Example Gazette obtained from the
state engineer's office shows the ditch took water on 41 days during the call." Code:
`water-state-cdss-dwr`, `foia_records`, `data_origin = primary_records`.

**Example 3 (precedence).** The same story also links to the state's public well data
portal for the well counts. Code `direct_link_data` for that pair (A.4).

### `secondary_citation`

**Definition.** The article attributes data to another news outlet or publication that
reported it, not to the source itself ("as the Example Gazette reported, state figures
show ..."). The original data source is not credited unless the article also cites it
independently.

**Include when**
- The data is attributed to another outlet's reporting, with or without a link to that
  outlet.
- The underlying data can be identified as a catalog source from the text.

**Exclude when**
- The article also cites the source directly (link, credit, or attribution): code that
  stronger type (A.4).
- The other publication is the agency's own report: that is the source itself, so code
  `named_attribution` or `direct_link_data`.

**Example 1.** "As Example Public Radio reported last month, state streamflow figures
show the river running at half its usual volume." Code: `water-state-cdss-dwr`,
`secondary_citation`, `is_secondary = 1`, `data_origin = unclear`.

**Example 2.** "Air quality monitors recorded the worst ozone season in a decade, the
Example Gazette found in an analysis of federal data." Code:
`pollution-fed-epa-aqs-airnow`, `secondary_citation`, `is_secondary = 1`.

**Example 3 (not this type).** "Ozone exceeded the federal standard on 41 days this
summer, according to EPA monitoring data first reported by the Example Gazette." The
article attributes the figure to EPA data itself: `named_attribution`.

---

## Part C. `coverage_tier`

`coverage_tier` is **computed**, not hand-coded, by `cejcorpus.frame.coverage_tier` from
the publication dates of a byline's qualifying articles. Coders check the inputs (which
articles qualify, which byline they belong to); the function applies the rule.

A **qualifying article** is a corpus article (methodology 1.3) with an environmental
primary subject and a Colorado nexus (`co_nexus = 1`), published in the study window
(2014-01-01 to present). Every installment of a series counts. A co-bylined article
counts once for each person on the byline. Staff and wire bylines
(`is_org_byline = 1`) get no tier.

The tier describes how much of a person's public work falls in the frame. It is not a
judgment of the person or their reporting (methodology 6.2).

### `dedicated-beat`

**Definition.** At least three qualifying articles within some rolling 24-month window:
the third is published before the 24-month anniversary of the first.

**Include when**
- Any three consecutive qualifying articles (by date) fit inside 24 months, at any point
  in the study window.

**Exclude when**
- Three or more articles exist but no three fit inside 24 months: `occasional`.

**Example 1.** Byline J-0001 (a staff reporter at a fictional daily): qualifying
articles on 2018-01-15, 2018-09-01, 2019-12-20. The third is before 2020-01-15:
`dedicated-beat`.

**Example 2.** Byline J-0002 (a freelancer): articles in 2014, 2017, then four in
2021-2022. The 2021-2022 cluster qualifies: `dedicated-beat`, even though the earlier
years were sparse.

### `occasional`

**Definition.** Two or more qualifying articles, but never three within 24 months.

**Include when**
- Two qualifying articles at any distance apart.
- Three or more spread so that no three fit inside 24 months.

**Exclude when**
- Exactly one qualifying article: `one-off`.

**Example 1.** Byline J-0003 (a general-assignment reporter): qualifying articles on
2016-01-10 and 2022-06-01: `occasional`.

**Example 2.** Byline J-0004: articles on 2018-01-15, 2019-06-01, and 2020-01-15. The
third falls on the 24-month anniversary, not before it: `occasional`.

### `one-off`

**Definition.** Exactly one qualifying article in the study window.

**Include when**
- One qualifying article, whatever else the person published outside the frame.

**Exclude when**
- Two or more qualifying articles: `occasional` or `dedicated-beat`.

**Example 1.** Byline J-0005 (a sports reporter): one article in 2019 about a race
canceled by wildfire smoke: `one-off`.

**Example 2.** Byline J-0006 (a student reporter): one 2023 explainer on a campus water
audit; their other work is about campus politics: `one-off`.

Analysts should filter on tier rather than treat every byline as an "environmental
journalist": a `one-off` byline is in the frame because of one article.

---

## Part D. Reliability: training, calibration, double-coding

Targets come from methodology 4.2: Krippendorff's alpha >= 0.80 on `citation_type`;
0.667-0.80 is tolerable only for exploratory fields, with the justification recorded.

### D.1 What is measured

- **Primary:** `citation_type` per (article, source) unit, nominal, with "not cited"
  (`none`) as a category. This is the field every coder must clear.
- **Derived:** presence (cited or not), from the same table.
- **Exploratory:** `data_origin` and `is_secondary`.
- `coverage_tier` is computed (Part C), so it is checked by tests, not by alpha.

`cejcorpus.reliability.alpha_from_coding` builds the units x coders table from `coding`
rows. A coder who coded an article but did not flag a source that another coder flagged
is counted as `none` for that pair. A coder who did not code the article is missing,
not `none`. The alpha implementation matches Krippendorff's published worked example
(nominal .743, ordinal .815, interval .849) and is tested against it.

### D.2 Rounds

Every coding row carries a `round`:

1. **`training`** - every new coder codes the same set of about 20 articles, then
   discusses every disagreement with the adjudicator. Not scored.
2. **`calibration`** - each coder independently codes a calibration batch of about 40
   articles, stratified by outlet x theme x year, that already has adjudicated
   reference labels. `reliability.coder_clearance` computes each coder's alpha against
   the reference. **A coder may code live data alone only after alpha >= 0.80.** A coder
   who misses it reviews the disagreements with the adjudicator and takes a different
   calibration batch. After two misses, the project manager and the subject-matter
   expert review the coder's assignment and the codebook rules involved. An undefined
   alpha (for example, a batch where every label is `none`) does not clear; use a more
   varied batch.
3. **`live`** - solo coding, plus the double-coded subsample (D.3).
4. **`adjudication`** - the resolved label for a disagreement (Part E), with
   `is_gold = 1`.

### D.3 The ~10% double-coding plan

- From each live coding batch, `reliability.double_coding_sample(articles, fraction=0.10,
  strata=("outlet_id", "theme", "year"), seed=...)` draws about 10% of articles, at least
  one per stratum. Record the seed in the run manifest so the draw can be reproduced.
- Each sampled article goes to a second coder, chosen so coder pairs rotate across
  outlets. Coders are not told which of their articles are double-coded.
- After each batch, compute alpha on the double-coded articles and cumulatively. Report
  both in `data/audit/reliability.md` with the number of units.
- If batch alpha drops below 0.80, hold a calibration session before the next batch
  (Part E), and re-check the affected coders with a new calibration batch.
- At the start of each semester, every new coder goes through D.2, and the cumulative
  alpha is re-reported for the returning team (methodology Phase 4).

The calibration batch and the reference labels are themselves built by human coders
and adjudicated (register rows M8 and M9). No calibration set exists yet: the corpus
has no articles until the governance items (#32-#36, #83) clear.

---

## Part E. Adjudication

**When.** Every disagreement in a double-coded or calibration unit; every
`agency_mention_ambiguous` code; any unit a coder flags in `notes` as unsure.

**Who.** A third coder who did not code the unit (the designated adjudicator; the CEJ
subject-matter contact or their delegate once #32 names one), or a consensus meeting of
the two coders with the adjudicator when the disagreement turns on a rule.

**How.**
1. The adjudicator sees both codes and both evidence notes, then the article.
2. They decide one label for the unit, citing the codebook rule (for example, "A.4
   precedence" or "B named_attribution, Exclude 1").
3. The decision is stored as a `coding` row with `round = 'adjudication'`,
   `is_gold = 1`, the adjudicator's coder ID, the `codebook_version`, and a short
   rationale in `notes`. The original codes are kept, never overwritten.
4. If the disagreement shows a gap or an unclear rule, the adjudicator proposes a
   codebook change. A MINOR or PATCH change is made by the subject-matter expert; a
   MAJOR change (a definition's meaning) is decided by consensus of the core roles
   (`docs/governance/GOVERNANCE.md`), recorded in `docs/reference/decision-log.md`, and
   triggers a review of codes assigned under the old rule.
5. Patterns of disagreement are reviewed at a calibration session at least once per
   coding batch while alpha is below 0.85, and at least once a month otherwise, to
   counter drift.

Adjudicated labels are the gold standard used to validate the citation detector
(`docs/detector-validation.md`, #35).

---

## Part F. Open questions for CEJ review (#32)

1. Should opinion pieces and newsletters count as qualifying articles for
   `coverage_tier`? This draft counts them (methodology keeps them in the corpus).
2. Is "exactly one qualifying article" the right line for `one-off`, or should a byline
   with two articles years apart also be `one-off`?
3. Does a link to an agency's data *documentation* page (not the data itself) count as
   `direct_link_data`? This draft says yes when the page belongs to the catalog source.
4. Should a chart credited to the outlet "using state data" without naming the agency be
   `embedded_viz` or `agency_mention_ambiguous`?
5. Is the 20-character minimum for evidence quotes (shared with the detector guardrails)
   right for coders' evidence excerpts as well?

---

## Part G. Changelog

- **0.1.0-draft (2026-12-09)** - First draft (#34): unit and procedure, precedence
  rule, six `citation_type` and three `coverage_tier` definitions with inclusion and
  exclusion criteria and invented examples, the reliability plan, and adjudication.
  Pending CEJ review (#32) and human calibration.
