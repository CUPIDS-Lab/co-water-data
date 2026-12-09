"""Telemetry discharge vs the monthly diversion totals (Moffat Tunnel, WY2024)."""
from dwr_structures import config, crosscheck


def test_moffat_tunnel_agrees_within_a_third_of_a_percent(demo_frames):
    cc = demo_frames["conveyance_crosscheck"]
    assert len(cc) == 12 and cc["complete_month"].all()
    assert (cc["diff_pct"].abs() < 0.35).all()
    s = crosscheck.summarize(cc)
    assert int(s["within_tolerance"].iloc[0]) == 12


def test_cfs_day_conversion():
    assert abs(config.CFS_DAY_IN_AF - 1.98347) < 1e-5


def test_only_the_total_diversion_class_is_compared(demo_frames):
    tot = crosscheck.monthly_divrec_totals(demo_frames["diversions_monthly"])
    assert len(tot) == 12                     # 4 classes x 12 months in, 1 class x 12 out
