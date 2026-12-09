"""The State of Colorado redistribution disclaimer helper (issue #92)."""
import json

from co_pipeline_core import disclaimer


def test_disclaimer_checker_ignores_wrapping_but_not_wording(tmp_path):
    md = tmp_path / "README.md"
    md.write_text("# x\n\n" + disclaimer.as_markdown().replace(" the State", "\n> the State") + "\n")
    js = tmp_path / "dataset.json"
    js.write_text(json.dumps({"d": [{"v": "intro"}, {"v": disclaimer.TEXT}]}))
    para = tmp_path / "paraphrase.md"
    para.write_text(disclaimer.TEXT.replace("has not verified", "did not verify"))
    partial = tmp_path / "partial.md"
    partial.write_text(disclaimer.PARAGRAPHS[0])

    assert disclaimer.missing_from([md, js, para, partial]) == [str(para), str(partial)]
    assert disclaimer.TERMS_URL.startswith("https://dwr.state.co.us/")
