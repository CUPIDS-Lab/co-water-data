"""Per-table transforms: reference joins, water classes, observation-code eras."""
import pandas as pd

from dwr_structures import clean, parsers, schema


def _raw(fixtures_dir, name, endpoint):
    from dwr_structures import config
    fields = config.load_sources_config()["endpoints"][endpoint]["fields"]
    return parsers.parse_page(fixtures_dir / name, fields)


def test_structures_join_reference_names_and_flag_conveyances(fixtures_dir):
    df = clean.clean_structures(_raw(fixtures_dir, "structures.json", "structures"),
                                {"0404634"})
    df = schema.validate("structures", df).set_index("wdid")
    adams = df.loc["0404634"]
    assert adams["divisionName"] == "South Platte" and adams["waterDistrictName"] == "Big Thompson River"
    assert adams["ciuCodeLong"].startswith("Active Structure")
    assert adams["latitude"] == 40.327596 and pd.isna(adams["coord_precision_deg"])
    assert adams["is_conveyance"] and not df.loc["0604655", "is_conveyance"]
    assert df.loc["0604655", "waterDistrictName"].startswith("Boulder")
    assert adams["porStart"] == "1989-08-19"


def test_water_classes_harmonize_the_class_number_name(fixtures_dir):
    wc = schema.validate("water_classes",
                         clean.clean_water_classes(_raw(fixtures_dir, "waterclasses.json",
                                                        "waterclasses")))
    assert "waterClassNum" in wc.columns and "waterclassNum" not in wc.columns
    totals = wc[wc["divrectype"] == "DivTotal"]
    # the total-diversion class number is 1 followed by the WDID
    assert set(totals["waterClassNum"].astype(str)) == {"1" + w for w in totals["wdid"]}


def test_water_classes_carry_the_structure_account_id(fixtures_dir):
    """#181: wdidAcctId is the structure's account, the suffix of wcIdentifier
    (``0404634.002 ...`` -> 2); blank on classes not tied to an account."""
    wc = schema.validate("water_classes",
                         clean.clean_water_classes(_raw(fixtures_dir, "waterclasses.json",
                                                        "waterclasses")))
    acct = wc[wc["wdidAcctId"].notna()]
    assert sorted(acct["wdidAcctId"].tolist()) == [1, 2, 4]
    suffix = acct["wcIdentifier"].str.extract(r"^\d{7}\.(\d{3}) ")[0].astype(int)
    assert (suffix.values == acct["wdidAcctId"].values).all()
    assert not wc.loc[wc["wdidAcctId"].isna(), "wcIdentifier"].str.match(r"^\d{7}\.").any()


def test_water_class_codes_vocabulary(fixtures_dir):
    wc = clean.clean_water_classes(_raw(fixtures_dir, "waterclasses.json", "waterclasses"))
    codes = schema.validate("water_class_codes", clean.water_class_codes(wc))
    lookup = {(r.part, r.code): r.description for r in codes.itertuples()}
    assert lookup[("source", "4")] == "Transbasin Water"
    assert lookup[("use", "Q")] == "Quantification of amount"
    assert set(codes["part"]) == {"source", "use", "type"}


def test_observation_code_meaning_depends_on_the_year():
    codes = pd.Series(["U", "U", "*", "k"])
    dates = pd.Series(["2005", "2015-06", "2020", "2012"])
    out = clean.obs_code_long(codes, dates)
    assert out[0] == "User Supplied" and out[1].startswith("User Supplied - Unknown")
    assert out[2] == "Observed" and pd.isna(out[3])       # lower-case k is not defined


def test_annual_records_split_by_recording_interval(fixtures_dir):
    df = schema.validate("diversions_annual",
                         clean.clean_diversions(_raw(fixtures_dir, "divrecyear.json",
                                                     "divrecyear"), "annual"))
    adams_2012 = df[(df["waterClassNum"] == 10404634) & (df["dataMeasDate"] == "2012")]
    assert sorted(adams_2012["measInterval"]) == ["Daily", "Monthly"]
    assert (df["measUnits"] == "ACFT").all()


def test_daily_dates_are_plain_dates(fixtures_dir):
    df = clean.clean_diversions(_raw(fixtures_dir, "divrecday.json", "divrecday"), "daily")
    assert df["dataMeasDate"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()
    assert (df["measUnits"] == "CFS").all()


def test_duplicate_class_rows_fold_into_one():
    raw = pd.DataFrame({"wdid": ["0602901"] * 2, "waterclassNum": [118564] * 2,
                        "useCode": ["7"] * 2, "porStart": [None] * 2, "porEnd": [None] * 2,
                        "useDescr": ["Change of Use Return Flows ", "Cumulative Accretion to river"]})
    out = clean.clean_water_classes(raw)
    assert len(out) == 1
    assert out["useDescr"].iloc[0] == "Change of Use Return Flows | Cumulative Accretion to river"
