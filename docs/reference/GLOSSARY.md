# Glossary

Plain-language definitions of the acronyms and specialist terms used across this project's docs, so a reader with none of the project's context can follow them. Linked from `README.md` and `AGENTS.md`; the accessibility checklist asks that terms also be expanded on first use in each doc.

## Agencies & data sources

- **DWR** — Colorado **Division of Water Resources** (the state water agency).
- **CDSS** — **Colorado's Decision Support Systems**, the DWR data platform whose API serves reservoir storage, surface-water, and station data (`dwr.colorado.gov`).
- **RISE** — the U.S. Bureau of Reclamation's **Reclamation Information Sharing Environment** (`data.usbr.gov/rise`), the source for Reclamation-owned reservoirs.
- **USBR / Reclamation** — the U.S. **Bureau of Reclamation**.
- **NWIS** — the USGS **National Water Information System**, the source for streamflow gages. Served by the legacy WaterServices API (`waterservices.usgs.gov`, decommissioned 2027-02-22) and its replacement, the USGS Water Data OGC API (`api.waterdata.usgs.gov/ogcapi`), which the streamflow pipeline uses since #74.
- **USGS** — U.S. **Geological Survey**.
- **NRCS** — the USDA **Natural Resources Conservation Service**, which runs the SNOTEL and snow-course networks.
- **AWDB** — NRCS's **Air and Water Database**, the REST API the snowpack pipeline pulls SNOTEL and snow-course data from (no key needed).
- **SNOTEL** — NRCS's **SNOw TELemetry** network: automated high-elevation stations that report snow water equivalent, snow depth, precipitation and temperature daily (records from about 1980). In AWDB its network code is `SNTL`.
- **snow course** — a fixed transect where surveyors measure snow depth and SWE by hand, usually monthly or semimonthly in winter; many Colorado courses go back to the 1930s. Near SNOTEL sites but not the same site.
- **NOAA** — the **National Oceanic and Atmospheric Administration**; **NCEI** is its National Centers for Environmental Information, the climate-data archive.
- **GHCN-Daily** — NOAA's **Global Historical Climatology Network – Daily**, the archive of daily station observations; **COOP** is NOAA's **Cooperative Observer Program**, the volunteer weather-station network that feeds it.
- **CoCoRaHS** — the **Community Collaborative Rain, Hail and Snow Network**, volunteer precipitation observers (founded at Colorado State University).
- **CoAgMet** — the **Colorado Agricultural Meteorological Network**, weather stations at farms run by Colorado State University.
- **NCWCD / Northern Water** — the **Northern Colorado Water Conservancy District**, which operates the C-BT project's delivery system and its own weather stations.
- **CWCB** — the **Colorado Water Conservation Board**, the state water-planning agency; with DWR it sits within **DNR**, the Colorado **Department of Natural Resources**.
- **OGC API** — a family of web-API standards from the **Open Geospatial Consortium**; USGS's new Water Data API follows it.
- **C-BT** — the **Colorado–Big Thompson** project, the trans-basin water system whose reservoirs (Carter, Horsetooth, Granby, …) are Reclamation-owned and sourced from RISE.
- **NREL** — the National Renewable Energy Laboratory, the DOE national lab in Golden, Colorado. Renamed the **National Laboratory of the Rockies (NLR)** by DOE on 2025-12-01; its site moved to `nlr.gov`. Both names and both hosts (`nrel.gov`, `nlr.gov`) refer to the same institution — see `AGENTS.md` and #75.
- **NLR** — the National Laboratory of the Rockies, NREL's name since 2025-12-01 (see **NREL**).
- **ECMC / COGCC** — Colorado's **Energy & Carbon Management Commission**, formerly the Colorado Oil & Gas Conservation Commission (renamed; both names appear in source history).
- **CEJ** — the **Center for Environmental Journalism** at CU Boulder, the project's journalism subject-matter partner.
- **CUPIDS Lab** — the **C**U **P**ublic **I**nterest **D**ata **S**cience Lab, the project's home.

## Measures & data terms

- **SWE** — **snow water equivalent**, the depth of water held in the snowpack (the snowpack pipeline's measure, #11).
- **acre-foot (AF)** — the volume of water covering one acre to a depth of one foot (~325,851 gallons); the unit for reservoir storage.
- **cfs** — **cubic feet per second**, the unit for streamflow discharge and reservoir release.
- **POR** — **period of record**: the span of dates a station or series has data for.
- **measType** — CDSS's name for a measurement type on its climate-station API (for example `MaxTemp`, `Precip`, `SnowSWE`).
- **vertical datum** — the reference surface elevations are measured from; it differs across agencies, so elevations are not directly comparable without accounting for it.
- **tidy-long** — a data shape with one observation per row (here: one site × date × variable), the canonical schema for the liberated datasets.
- **API** — **application programming interface**: here, a web address a program can query to get data back as JSON or CSV instead of a web page.
- **CSV** — **comma-separated values**, a plain-text table format any spreadsheet or programming language can open; every liberated dataset ships as one.
- **enclosure** — a public dataset becoming harder to reach: moved behind a login, a paywall, a request process or a vendor. The catalog's `enclosure_flag` records this risk per source.
- **erosion** — a public dataset disappearing or degrading: taken offline, decommissioned, frozen, or no longer updated. The catalog's `erosion_flag` records this risk per source.
- **cross-source reconciliation** — checking one agency's numbers against an independent source for the same thing (for example USGS and DWR records of the same river gage) to catch errors.
- **provenance / `run_id`** — the record of where each row came from and which pipeline run produced it.
- **WDID** — **Water District Identifier**, DWR's seven-digit id for a structure (ditch, reservoir, well …); its first two digits are the water district. The district and division code lists are in `pipelines/dwr-reference/` (#94).
- **Water division / water district** — DWR's administrative units: 7 divisions (one per major river basin) split into 78 water districts, each overseen by a water commissioner.
- **GNIS id** — the USGS **Geographic Names Information System** identifier of a named feature; DWR's stream network keys each stream on it.
- **PLSS** — the **Public Land Survey System**, the U.S. grid of townships, sections and quarter-sections used to locate wells and land parcels.

## Research & methodology

- **TDM** — **text and data mining**: the non-consumptive analysis of in-copyright text (here, news articles) that underpins the project's fair-use posture.
- **coverage_tier** — a journalist's level of environmental reporting (dedicated beat / frequent / occasional), used to avoid mislabeling a one-off contributor as an "environmental journalist."
- **citation_type** — the six-way classification of how a news article references a public dataset (defined in the draft codebook, [`corpus/docs/codebook.md`](../../corpus/docs/codebook.md)).
- **Krippendorff's α (alpha)** — a chance-corrected measure of inter-coder agreement; the project targets α ≥ 0.80 before scaling human coding.

## Publishing & standards

- **FAIR** — **F**indable, **A**ccessible, **I**nteroperable, **R**eusable; the open-data principles the project aims at.
- **CARE** — **C**ollective benefit, **A**uthority to control, **R**esponsibility, **E**thics; the principles for Indigenous data governance (a hard gate where Indigenous data is implicated).
- **DOI** — **Digital Object Identifier**, the permanent citable identifier minted when a dataset is deposited to Dataverse.
- **Dataverse** — the open-source research-data repository (here, Harvard Dataverse) used to archive liberated datasets for a citable DOI.
- **UNF** — **Universal Numeric Fingerprint**, Dataverse's content hash that lets a specific dataset version be cited and verified.
- **OKF** — **Open Knowledge Format**, the concept-catalog bundle planned for L5 publication.
- **Datasette / Quarto** — the tools planned for the L5 public site (a queryable data catalog and a documentation site).
- **R2** — **Cloudflare R2**, the object storage for bulk artifacts (raw HTML, archived snapshots).
