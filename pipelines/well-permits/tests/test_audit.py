"""Count reconciliation (REST vs the Socrata mirror) and the snapshot summary."""
import json

import pandas as pd

from well_permits import audit, pipeline


def test_reconcile_counts_explains_the_socrata_gap(fixtures_dir):
    rest = audit.rest_counts(json.loads((fixtures_dir / "dwr_wellpermit_counts.json").read_text()))
    soc = audit.socrata_counts(json.loads((fixtures_dir / "socrata_wumm_counts.json").read_text()))
    assert sum(rest.values()) == 652_181                   # issue #99's REST total
    table = audit.reconcile_counts(rest, soc).set_index("division")
    assert table.loc["total", "socrata_minus_rest"] == 2_351   # issue #99's gap
    assert table.loc["none", "socrata"] == 2_704               # rows with no division
    assert table.loc["1", "socrata_minus_rest"] == 348_548 - 348_771
    text = audit.reconcile_markdown(table.reset_index())
    assert "+2,351" in text and "2,704" in text and "-353" in text


def test_reconcile_flags_an_incomplete_pull():
    table = audit.reconcile_counts({1: 100, 2: 50}, {1: 100, 2: 50, None: 5},
                                   fetched={1: 100, 2: 20, None: 4})
    assert table.set_index("division").loc["none", "fetched"] == 4
    assert "Divisions where the snapshot holds fewer raw rows than REST reports: 2" in \
        audit.reconcile_markdown(table)


def test_demo_run_publishes_and_audits(sandbox):
    assert pipeline.run(mode="demo", vintage="2026-12-09", log=lambda *_: None) == 0
    permits = pd.read_csv(sandbox / "processed" / "well-permits.csv", dtype={"receipt": str})
    assert set(permits["snapshot_date"]) == {"2026-12-09"}
    assert permits["run_id"].nunique() == 1
    assert len(permits) == 10                       # 13 raw rows, 3 exact duplicates
    assert permits["division"].isna().sum() == 1    # the no-division record is kept
    summary = (sandbox / "audit" / "summary-latest.md").read_text()
    assert "Cells holding exactly one well" in summary
    assert "rows with more precision = **0**" in summary
    assert "+2,351" in summary
    prov = pd.read_csv(sandbox / "processed" / "provenance.csv")
    assert set(prov["source"]) == {"dwr_wellpermit", "gwc_final_permits"}
    assert prov["source_url"].str.contains("fields=|%24select=").all()


def test_duplicate_contact_rows_collapse():
    from well_permits import clean, sources
    row = {c: None for c in sources.WELLPERMIT_FIELDS}
    row.update(receipt="1", division=1, latitude=39.123456, longitude=-105.123456,
               locationType="Well (Application/Permit)")
    raw = pd.DataFrame([row, row, dict(row, latitude=39.1234)])   # 2 contacts + a re-spot
    out = clean.build_permits(raw, "2026-12-09", "r1")
    assert len(out) == 1 and out.loc[0, "latitude"] == 39.12
