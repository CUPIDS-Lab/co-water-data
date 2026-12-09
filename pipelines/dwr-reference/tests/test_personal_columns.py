"""GOVERNANCE.md §Personal information, rule 6: no person-identifying column is
requested or published (issue #93). Reference tables name no one; this keeps it so."""
import re

import pandas as pd

from dwr_reference import config, schema

# Rule 2's drop list (DWR REST spellings), plus any name/address/phone/email/parcel field.
DROPPED = {"contactName", "contactType", "contactAddress", "contactCity",
           "contactStateOrProvince", "contactPostalCode", "physicalAddress", "physicalCity",
           "physicalStateOrProvince", "physicalPostalCode", "parcelName", "parcelId", "utmX",
           "utmY", "coordsNs", "coordsNsDir", "coordsEw", "coordsEwDir", "section", "q160",
           "q40", "q10", "wellName", "contact", "associatedContacts", "structureName",
           "waterRightName", "primaryName", "primaryContact", "applicantName", "inspector",
           "assignedTo", "claimant", "measMadeBy"}
PATTERN = re.compile(r"^(contact|physical|parcel)|owner|applicant|claimant|address|phone|email",
                     re.IGNORECASE)


def _bad(columns) -> list[str]:
    return sorted(c for c in columns if c in DROPPED or PATTERN.search(c))


def test_fetch_column_lists_are_person_free():
    tables = config.load_sources_config()["dwr_rest"]["tables"]
    for name, spec in tables.items():
        assert _bad(spec["fields"]) == [], name


def test_published_schemas_are_person_free():
    for spec in schema.BOUNDARY_TABLES.values():
        assert _bad(spec["columns"].values()) == []
    for name in schema.ALL_TABLES:
        header = pd.read_csv(config.LOOKUPS / f"{name}.csv", nrows=0).columns
        assert _bad(header) == [], name
