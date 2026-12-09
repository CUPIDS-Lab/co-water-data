# References

Each entry has a stable anchor. Cite entries from other files as `[R12](references.md#r12)`. Entries are grouped by type, and numbers are **never reused**: when a source is superseded, add a new entry and mark the old one rather than renumbering.

**Access notes.**

- "Accessed" dates are 2026-12-08/09 unless stated otherwise.
- **"Read"** means the full text was read for this dossier.
- **"Via search excerpt"** means only a search-engine summary or excerpt was seen. Such entries are weaker; re-check them before relying on them.
- C.R.S. text was read from the 2024 Colorado Revised Statutes as mirrored at `colorado.public.law`, which states it is current through the 2025 session. The official text is published by the Colorado General Assembly (`leg.colorado.gov`), and current law should be checked there.

---

## A. Primary inputs (the supplied PDFs and DWR web/data sources)

<a id="r1"></a>**R1.** Grantham, Joseph (Jody). *Synopsis of Colorado Water Law.* Revised edition, 2016 (the preface calls it the 7th edition; first printed 1989; revised 1991, 1999, 2006, 2011, 2016). Denver: Colorado Division of Water Resources, Office of the State Engineer (Dick Wolfe, State Engineer). 40 pp. (front matter i–iv, text pp. 1–35). **Read in full.** *Page citations use printed page numbers; PDF page = printed page + 5.* The PDF metadata lists "Joanna Williams" as document author (likely the file preparer) and a modification date of 2024-12-05. The title page names Grantham, "Hearing Officer," as author.

<a id="r2"></a>**R2.** Colorado Division of Water Resources, Department of Natural Resources. *Beginners Guide to Colorado Water Rights.* July 2020. 2 pp. **Read in full.** No individual author is named.

<a id="r3"></a>**R3.** Colorado Division of Water Resources. "Water Administration." https://dwr.colorado.gov/services/water-administration. **Not reached:** HTTP 403 (CloudFront "Request blocked") on 2026-12-09 via curl and WebFetch. Its contents are *not* summarized anywhere in this dossier.

<a id="r4"></a>**R4.** Colorado Division of Water Resources. *CDSS REST Web Services, API v2* (help page: https://dwr.state.co.us/Rest/GET/Help; base `https://dwr.state.co.us/Rest/GET/api/v2/`). Live queries were run 2026-12-08 (local Mountain time) against `referencetables/waterdivision`, `waterdistrict`, `designatedbasin`, `managementdistrict`; `administrativecalls/active`; `waterrights/netamount`; `waterrights/transaction`; `structures`; `structures/divrec/divrecday`; `structures/divrec/waterclasses`. Each query's `ResultDateTime` was recorded. Results are snapshots.

<a id="r5"></a>**R5.** Colorado Division of Water Resources, Division One – South Platte River. "Administration Guideline: Administration Number (aka Holt Number)." July 28, 2009. 2 pp. **Read in full**, from a third-party mirror: https://waterinfo.org/files/fc34676c7/WaterRight_AdminNumber.pdf (PDF metadata author: Scott Cuthbertson). The formula was independently confirmed against DWR `adminNumber` values ([R4](#r4)).

## B. Colorado Constitution

<a id="r6"></a>**R6.** Colo. Const. art. XVI, § 5 ("Water of streams public property"). Text as quoted in [R1](#r1), p. 2.

<a id="r7"></a>**R7.** Colo. Const. art. XVI, § 6 ("Diverting unappropriated water – priority – preferred uses"). Text as quoted in [R1](#r1), p. 2.

## C. Colorado statutes (C.R.S. Title 37)

<a id="r8"></a>**R8.** Water Right Determination and Administration Act of 1969, C.R.S. §§ 37-92-101 et seq. (short title, § 37-92-101). https://colorado.public.law/statutes/crs_37-92-101

<a id="r9"></a>**R9.** C.R.S. § 37-92-102 (legislative declaration; basic tenets), esp. (1)(a) (public ownership, integration of tributary groundwater) and (2)(d) (no reduction of a diversion unless it would benefit seniors). **Read.**

<a id="r10"></a>**R10.** C.R.S. § 37-92-102(3) (CWCB's exclusive authority to appropriate and acquire instream flows and natural lake levels). **Read.**

<a id="r11"></a>**R11.** C.R.S. § 37-92-103 (definitions): (2) abandonment, including tolling provisions; (3)(a) appropriation and anti-speculation; (4) beneficial use; (5) change of water right; (6) conditional water right; (9) plan for augmentation; (11) groundwater; (12) water right. **Read.**

<a id="r12"></a>**R12.** C.R.S. § 37-92-201 (the seven water divisions). **Read.**

<a id="r13"></a>**R13.** C.R.S. § 37-92-202 (division engineers; water commissioners at (3), per [R1](#r1), p. 4).

<a id="r14"></a>**R14.** C.R.S. § 37-92-203 (water judges; exclusive jurisdiction; annual designation by the Supreme Court). **Read.**

<a id="r15"></a>**R15.** C.R.S. § 37-92-301 (administration and distribution of waters), esp. (4)(a)(I) (diligence application "in every sixth calendar year") and (4)(c) (economic conditions and permits not grounds to deny diligence). **Read.**

<a id="r16"></a>**R16.** C.R.S. §§ 37-92-302 to -305 (applications and resume, referee rulings, water judge proceedings, standards including § 37-92-305(3.5) simple changes and (6)(a) well consultations). Summarized via [R1](#r1), pp. 24, 29–31.

<a id="r17"></a>**R17.** C.R.S. § 37-92-306 (priorities junior to prior awards; postponement). **Read.**

<a id="r18"></a>**R18.** C.R.S. § 37-92-308 (substitute water supply plans). Checked by title; content via [R1](#r1), pp. 26–28.

<a id="r19"></a>**R19.** C.R.S. § 37-92-309 (interruptible water supply agreements). Checked by title; content via [R1](#r1), p. 28. `[Amended since 2016; check current terms.]`

<a id="r20"></a>**R20.** C.R.S. § 37-92-401 (tabulations of priorities; decennial abandonment lists). **Read.**

<a id="r21"></a>**R21.** C.R.S. § 37-92-502 (orders as to waste, diversions, or distribution of water), esp. (2)(a) (curtailment, material injury, futile call) and (2)(b) (pre-1981 gravel-pit evaporation). **Read.**

<a id="r22"></a>**R22.** C.R.S. § 37-92-602 (exemptions: exempt wells). **Read** (relevant parts).

<a id="r23"></a>**R23.** Colorado Groundwater Management Act, C.R.S. §§ 37-90-101 et seq. (short title, § 37-90-101), esp. § 37-90-103 (definitions: (6) designated groundwater, (10.5) nontributary, (10.7) not-nontributary, (19) groundwater, (21) well). **Read** (definitions).

<a id="r24"></a>**R24.** C.R.S. § 37-90-104 (Ground Water Commission: composition). **Read.**

<a id="r25"></a>**R25.** C.R.S. § 37-90-137 (permits to construct wells outside designated basins), esp. (2), (4), (9). Checked by title; content via [R1](#r1), pp. 10, 12–13, 18.

<a id="r26"></a>**R26.** C.R.S. §§ 37-60-101 et seq., esp. § 37-60-102 (Colorado Water Conservation Board: creation and purpose). **Read.**

<a id="r27"></a>**R27.** Colorado Water for the 21st Century Act, C.R.S. §§ 37-75-101 et seq. (short title, § 37-75-101), esp. § 37-75-104 (basin roundtables) and § 37-75-105 (Interbasin Compact Committee). **Read** (§§ 101, 104).

<a id="r28"></a>**R28.** C.R.S. §§ 37-80-101 to -111 (State Engineer), with § 37-80-102 (general duties). Checked by title; content via [R1](#r1), p. 3.

<a id="r29"></a>**R29.** Water Conservancy Act, C.R.S. §§ 37-45-101 et seq. (short title, § 37-45-101).

<a id="r30"></a>**R30.** Statutory water conservation districts: Colorado River Water Conservation District, C.R.S. § 37-46-101 et seq. (§ 37-46-101 legislative declaration and § 37-46-104 board **read**); Southwestern WCD, § 37-47; Rio Grande WCD, § 37-48; Republican River WCD, § 37-50 (titles checked).

<a id="r31"></a>**R31.** C.R.S. §§ 37-96.5-101 et seq. (rooftop precipitation collection; enacted by HB16-1005), esp. § 37-96.5-103. **Read.** See also [R1](#r1), p. 17.

<a id="r32"></a>**R32.** C.R.S. § 37-83-105 (owner may loan agricultural water right [to the CWCB for instream flow]). Title checked. See [R80](#r80) for amendments, including SB 24-197.

<a id="r33"></a>**R33.** C.R.S. §§ 37-80.5-104, -104.5 (water banks). Via [R1](#r1), p. 28.

<a id="r34"></a>**R34.** C.R.S. § 37-87-101 (right to store water) and §§ 37-87-105 to -110 (dam safety). Via [R1](#r1), pp. 31–34.

## D. Interstate compacts and Supreme Court decrees

<a id="r35"></a>**R35.** Colorado River Compact (1922), C.R.S. § 37-61-101. Art. III **read**.

<a id="r36"></a>**R36.** Upper Colorado River Basin Compact (1948), C.R.S. § 37-62-101. Art. III apportionment percentages **read**.

<a id="r37"></a>**R37.** La Plata River Compact (1922), C.R.S. § 37-63-101.

<a id="r38"></a>**R38.** Animas-La Plata Project Compact (1968), C.R.S. § 37-64-101.

<a id="r39"></a>**R39.** South Platte River Compact (1923), C.R.S. § 37-65-101. Arts. IV–VI dates **read**.

<a id="r40"></a>**R40.** Rio Grande Compact (1938), C.R.S. § 37-66-101.

<a id="r41"></a>**R41.** Republican River Compact (1942; consented to by Congress 1943), C.R.S. § 37-67-101.

<a id="r42"></a>**R42.** Amended Costilla Creek Compact (1963), C.R.S. § 37-68-101.

<a id="r43"></a>**R43.** Arkansas River Compact (1948), C.R.S. § 37-69-101, esp. Art. IV-D.

<a id="r44"></a>**R44.** *Nebraska v. Wyoming*, 325 U.S. 589 (1945) (North Platte decree; modified 1953, 2001).

<a id="r45"></a>**R45.** *Wyoming v. Colorado*, 353 U.S. 953 (1957) (Laramie River decree). See also *Wyoming v. Colorado*, 259 U.S. 419 (1922) `[verify]`.

<a id="r46"></a>**R46.** Kelly, Alexa. "Agreements Governing Colorado's Rivers." Memorandum to Interested Persons, Colorado Legislative Council Staff, Sept. 24, 2025. https://content.leg.colorado.gov/sites/default/files/r25-750-interstate-compacts-decrees-memoranda-and-treaties-for-river-accessible.pdf. **Read.** *Caution: contains factual errors on the 1922 compact basins and the delivery figure, the South Platte season end date, the Sand Creek revision year, and the North Platte filing date (see [04](04-interstate-compacts.md) §2). Use it for the count and overview only.*

<a id="r47"></a>**R47.** Colorado State University, Colorado Water Knowledge. "Agreements, Compacts & Treaties." https://waterknowledge.colostate.edu/water-management-administration/agreements-compacts-treaties/. **Read.** No update date shown.

## E. Interstate litigation

<a id="r48"></a>**R48.** *Kansas v. Colorado*, 514 U.S. 673 (1995) (post-compact well pumping violated Art. IV-D). Via search excerpt and the govinfo listing. Later opinions are reported at 533 U.S. 1 (2001), 543 U.S. 86 (2004), and 556 U.S. 98 (2009) `[verify]`.

<a id="r49"></a>**R49.** Kansas Department of Agriculture, Division of Water Resources. "Kansas–Colorado Arkansas River Compact" (fact page). https://agriculture.ks.gov/dwr/interstate-rivers-and-compacts/kansas-colorado-arkansas-river-compact. Via search excerpt: April 2005 payment of more than $34 million; March 9, 2009 judgment and decree with Hydrologic-Institutional Model. `[verify by reading]`

<a id="r50"></a>**R50.** *Kansas v. Nebraska*, 574 U.S. 445 (2015) (Republican River Compact).

<a id="r51"></a>**R51.** *Texas v. New Mexico and Colorado*, No. 141, Original (U.S.). Docket summary: SCOTUSblog, https://www.scotusblog.com/cases/case-files/texas-v-new-mexico-and-colorado. **Read**: decision of Mar. 5, 2018; opinion of June 21, 2024 denying the motion to enter a consent decree (5–4); decree entered May 26, 2026; U.S. claims dismissed June 8, 2026. Reporter citations for 2018 and 2024 `[verify]`.

<a id="r52"></a>**R52.** Republican River Compact Administration, 2016 resolution on South Fork acreage retirement, and RRCA 2024 resolution acknowledging Colorado's 2024 acreage goal (Nebraska DNR-hosted PDFs); Colorado Politics, "Colorado meets compact obligations for Republican River, officials say," Jan. 6, 2025. Via search excerpts. `[verify by reading the resolutions]`

## F. Colorado River operations (time-sensitive)

<a id="r53"></a>**R53.** U.S. Department of the Interior. "Interior Department Finalizes Plans for 2027-2028 Colorado River Operations." Press release, Aug. 21, 2026. https://www.doi.gov/pressreleases/interior-department-finalizes-plans-2027-2028-colorado-river-operations. **Read.**

<a id="r54"></a>**R54.** U.S. Bureau of Reclamation. *Record of Decision, Post-2026 Colorado River Reservoir Operations* (https://www.usbr.gov/ColoradoRiverBasin/post2026/decision-doc/P26_RecordofDecision_Final.pdf) and *2027–2028 Operating Guidelines* (https://www.usbr.gov/ColoradoRiverBasin/post2026/decision-doc/2027-2028OperatingGuidelines_Final.pdf). **Not retrieved** (usbr.gov returned empty replies to this environment). URLs and the July 31, 2026 Final EIS date come from search results `[verify]`.

<a id="r55"></a>**R55.** Kiowa County Press staff. "Fall floods lift Lake Powell's outlook by 27 feet, but Lake Mead is still headed lower." Kiowa County Press, Nov. 28, 2026 (reporting Reclamation data and the Nov. 16, 2026 24-Month Study). https://kiowacountypress.net/content/fall-floods-lift-lake-powells-outlook-27-feet-lake-mead-still-headed-lower. **Read.**

<a id="r56"></a>**R56.** "Colorado River negotiators stumble past federal deadline without joint agreement." *The Colorado Sun*, Nov. 11, 2025. https://coloradosun.com/2025/11/11/colorado-river-negotiators-stumble-past-federal-deadline-without-joint-agreement/. Headline and excerpt only (full fetch rate-limited). Corroborated by [R95](#r95).

<a id="r57"></a>**R57.** Kiowa County Press staff. "Governor Polis declares statewide drought emergency, activates Phase 3 response plan." June 9, 2026. **Read.** Plus *The Colorado Sun*, "Colorado declares statewide drought emergency," June 4, 2026 (https://coloradosun.com/2026/06/04/colorado-declares-statewide-drought-emergency/; via search excerpt: early-March peak, "lowest since 1987," about 58% of normal).

## G. Court decisions (Colorado and federal)

<a id="r58"></a>**R58.** *Coffin v. Left Hand Ditch Co.*, 6 Colo. 443 (1882).

<a id="r59"></a>**R59.** *Colorado River Water Conservation Dist. v. Vidler Tunnel Water Co.*, 197 Colo. 413, 594 P.2d 566 (1979).

<a id="r60"></a>**R60.** *High Plains A&M, LLC v. Southeastern Colorado Water Conservancy Dist.*, 120 P.3d 710 (Colo. 2005).

<a id="r61"></a>**R61.** *Pagosa Area Water & Sanitation Dist. v. Trout Unlimited*, 170 P.3d 307 (Colo. 2007); and 219 P.3d 774 (Colo. 2009) `[verify second citation]`.

<a id="r62"></a>**R62.** *Empire Lodge Homeowners' Ass'n v. Moyer*, 39 P.3d 1139 (Colo. 2002). Via [R1](#r1), p. 26.

<a id="r63"></a>**R63.** *City of Florence v. Board of Waterworks of Pueblo*, 793 P.2d 148 (Colo. 1990). Via [R1](#r1), p. 26.

<a id="r64"></a>**R64.** *Beaver Park Water, Inc. v. City of Victor*, 649 P.2d 300 (Colo. 1982). Via [R1](#r1), p. 29.

<a id="r65"></a>**R65.** *Town of De Beque v. Enewold*, 199 Colo. 110, 606 P.2d 48 (1980). Via [R1](#r1), p. 23.

<a id="r66"></a>**R66.** *City of Colorado Springs v. Yust*, 126 Colo. 289, 249 P.2d 151 (Synopsis gives 1951; reporter volume suggests 1952 `[verify]`); *Green v. Chaffee Ditch Co.*, 150 Colo. 91, 371 P.2d 775 (1962). Via [R1](#r1), p. 24.

<a id="r67"></a>**R67.** *Hallenbeck v. Granby Ditch & Reservoir Co.*, 144 Colo. 485, 357 P.2d 358 (1960). Via [R1](#r1), p. 25.

<a id="r68"></a>**R68.** *Three Bells Ranch Assocs. v. Cache La Poudre Water Users Ass'n*, 758 P.2d 164 (Colo. 1988); *Zigan Sand & Gravel, Inc. v. Cache La Poudre Water Users Ass'n*, 758 P.2d 175 (Colo. 1988). Via [R1](#r1), pp. 9, 25.

<a id="r69"></a>**R69.** *Vance v. Wolfe*, 205 P.3d 1165 (Colo. 2009). Via [R1](#r1), pp. 10, 13.

<a id="r70"></a>**R70.** *Kelly Ranch v. Southeastern Colorado Water Conservancy Dist.*, 191 Colo. 65, 550 P.2d 297 (1976); *In re Application of Turkey Canon Ranch Ltd.*, 937 P.2d 739 (Colo. 1997). Via [R1](#r1), pp. 15–16.

<a id="r71"></a>**R71.** *Southeastern Colorado Water Conservancy Dist. v. Rich*, 625 P.2d 977 (Colo. 1981). Via [R1](#r1), p. 8.

<a id="r72"></a>**R72.** Designated-groundwater cases cited in [R1](#r1), p. 11 n.1: *State ex rel. Danielson v. Vickroy*, 627 P.2d 752 (Colo. 1981); *North Kiowa-Bijou Mgmt. Dist. v. Ground Water Comm'n*, 505 P.2d 377 (Colo. 1973); *Danielson v. Kerbs AG, Inc.*, 646 P.2d 363 (Colo. 1982); *Upper Black Squirrel Creek v. Goss*, 993 P.2d 1177 (Colo. 2000); *Gallegos v. Colo. Ground Water Comm'n*, 147 P.3d 20 (Colo. 2006).

<a id="r73"></a>**R73.** *Simpson v. Bijou Irrigation Co.*, 69 P.3d 50 (Colo. 2003). `[Holding summary in 05 to be verified against the opinion.]`

<a id="r74"></a>**R74.** *Alamosa-La Jara Water Users Protection Ass'n v. Gould*, 674 P.2d 914 (Colo. 1983).

<a id="r75"></a>**R75.** *Colorado River Water Conservation Dist. v. Colorado Water Conservation Bd.*, 197 Colo. 469, 594 P.2d 570 (1979) (upholding the instream flow statute). `[verify citation]`

<a id="r76"></a>**R76.** *Front Range Resources, LLC v. Colorado Ground Water Comm'n*, 2018 CO 25 (Colo. 2018). Via search excerpt (Justia). `[verify reporter]`

<a id="r77"></a>**R77.** *Winters v. United States*, 207 U.S. 564 (1908).

<a id="r78"></a>**R78.** *San Antonio, Los Pinos & Conejos River Acequia Preservation Ass'n v. Special Improvement Dist. No. 1 of the Rio Grande Water Conservation Dist.*, No. 10SA224 (Colo. 2011) (affirming the Subdistrict No. 1 plan). `[verify case name and reporter: 270 P.3d 927]`

## H. Policy, plans, legislation, news, and research

<a id="r79"></a>**R79.** Colorado Water Conservation Board. *Colorado Water Plan* (2023 update; approved by the CWCB board Jan. 24, 2023; original plan 2015). https://cwcb.colorado.gov/colorado-water-plan (blocked here). Executive Summary PDF: https://dnrweblink.state.co.us/CWCB/0/edoc/225394/2023_Executive-Summary_WCAG.pdf. Via search excerpts and the Governor's Office release. `[verify by reading]`

<a id="r80"></a>**R80.** Kelly, Alexa. "Colorado's Instream Flow Program." Issue Brief, Colorado Legislative Council Staff, March 2026. https://content.leg.colorado.gov/sites/default/files/r25-747-colorados-instream-flow-program-accessible.pdf. **Read.**

<a id="r81"></a>**R81.** "Shoshone water rights acquisition approved by Colorado board." *Colorado Politics*, Nov. 20, 2025; CWCB news release "Colorado Water Conservation Board Votes to Advance Shoshone Water Rights" (blocked here). Via search excerpts (water court case 25CW3177; December 2023 $99 million purchase agreement). Corroborated in part by [R80](#r80).

<a id="r82"></a>**R82.** Colorado Ute Indian Water Rights Settlement Act of 1988, Pub. L. No. 100-585, 102 Stat. 2973; Colorado Ute Settlement Act Amendments of 2000, Pub. L. No. 106-554, app. D, tit. III `[verify Statutes at Large citations]`. Background via [R46](#r46) and the govinfo "Colorado Ute Indian Water Rights Settlement Act" listing.

<a id="r83"></a>**R83.** Colorado General Assembly. HJR26-1017, "Ute Water Rights" (2026 Regular Session). https://leg.colorado.gov/bills/hjr26-1017. **Read** (status: adopted; signed by the presiding officers Apr. 1, 2026).

<a id="r84"></a>**R84.** Division 3 Water Court, Case No. 2015CW3024, decree approving the State Engineer's Rules Governing the Withdrawal of Groundwater in Water Division No. 3 (March 2019). Decree PDF hosted by the Rio Grande Water Conservation District: https://rgwcd.specialdistrict.org/files/a635ebbe9/Decree_Case_No_15CW3024.pdf. Via search excerpts and Division 3 annual reports. `[verify by reading]`

<a id="r85"></a>**R85.** Smith, Jerd, and Michael Booth. "Big city water buy-ups in the Lower Arkansas Valley are raising alarms as age-old battles erupt again." *The Colorado Sun*, Aug. 4, 2024 (updated Apr. 9, 2026). https://coloradosun.com/2024/08/04/lower-arkansas-valley-water-rights/. **Read.**

<a id="r86"></a>**R86.** "Colorado buy-and-dry water deals and revegetation." *The Colorado Sun*, Mar. 16, 2026. https://coloradosun.com/2026/03/16/colorado-buy-and-dry-water-deals-revegetation/. Via search excerpt. `[verify by reading]`

<a id="r87"></a>**R87.** Udall, Bradley, and Jonathan Overpeck. "The twenty-first century Colorado River hot drought and implications for the future." *Water Resources Research* 53, no. 3 (2017): 2404–2418. https://doi.org/10.1002/2016WR019638. Abstract **read**.

<a id="r88"></a>**R88.** Milly, P. C. D., and K. A. Dunne. "Colorado River flow dwindles as warming-driven loss of reflective snow energizes evaporation." *Science* 367, no. 6483 (2020): 1252–1255. https://doi.org/10.1126/science.aay9187. Abstract **read**.

<a id="r89"></a>**R89.** Hoerling, Martin, Joseph Barsugli, Ben Livneh, Jon Eischeid, et al. "Causes for the Century-Long Decline in Colorado River Flow." *Journal of Climate* 32, no. 23 (2019): 8181–8203. https://doi.org/10.1175/JCLI-D-19-0207.1. Abstract **read**.

<a id="r90"></a>**R90.** Colorado Judicial Branch. "Water Courts." https://www.coloradojudicial.gov/water-courts. **Read** (division court locations; water judges and referees; ground water judges; resumes).

<a id="r91"></a>**R91.** Colorado State University, Colorado Water Knowledge. "Water Rights" and "Administration of Water Rights." https://waterknowledge.colostate.edu/water-management-administration/water-rights/. **Read.**

<a id="r92"></a>**R92.** Payne, Emily. "A Colorado Water Trial Could Decide the Future of an Agricultural Valley." *Inside Climate News*, Oct. 4, 2026. https://insideclimatenews.org/news/04102026/san-luis-valley-water-trial/. **Read.**

<a id="r93"></a>**R93.** Clean Water Act § 404, 33 U.S.C. § 1344 (permits for dredged or fill material).

<a id="r94"></a>**R94.** Northern Colorado Water Conservancy District (Northern Water). "About Us." https://www.northernwater.org/about-us. **Read.**

<a id="r95"></a>**R95.** Goodland, Marianne. "With guidelines expiring, federal agency releases draft plan for Colorado River operations." *Colorado Politics*, Jan. 19, 2026 (updated Jan. 23, 2026). https://www.coloradopolitics.com/2026/01/19/with-guidelines-expiring-federal-agency-releases-draft-plan-for-colorado-river-operations/. **Read.**

## I. Recommended but not consulted

- Colorado Water Courts. *Non-Attorney's Guide to Colorado Water Courts* (recommended in [R2](#r2), p. 2).
- Water Education Colorado. *Citizen's Guide* series, including *Citizen's Guide to Colorado Water Law* and *Citizen's Guide to Colorado's Interstate Water Compacts* (3rd ed.) (recommended in [R2](#r2), p. 2; cited by [R46](#r46)).
- Colorado Division of Water Resources. *Beginners Guide to Water Administration* (2020) and *Beginners Guide to Augmentation Plans for Wells* (2020) (listed in [R2](#r2), p. 2; on the blocked host).
