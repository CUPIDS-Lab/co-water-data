import io

from cejcorpus import pipeline


def test_dry_run_reports_the_plan_and_the_closed_gate():
    out = io.StringIO()
    assert pipeline.dry_run(out) == 0
    text = out.getvalue()
    assert "ingest gate: BLOCKED" in text
    assert "9 tables" in text
    for stage in pipeline.STAGES:
        assert stage.notebook in text


def test_live_mode_is_refused(capsys):
    assert pipeline.main(["--live"]) == 2
    assert capsys.readouterr().err
